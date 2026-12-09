"""Servidor do Jarvis para o celular. Roda dentro do jarvis_gui.py (usa o mesmo Whisper)."""
import base64, hmac, json, os, secrets, socket, subprocess, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

from confirmacao import interpretar_resposta
import criador

# ---------- AJUSTES ----------
PORTA = 8765
IP_TAILSCALE = ""            # deixe vazio para detectar sozinho (ex.: "100.84.23.117")
TAMANHO_MAX = 12 * 1024 * 1024
# -----------------------------

PASTA = os.path.dirname(os.path.abspath(__file__))
PASTA_WEB = os.path.join(PASTA, "web")
ARQ_TOKEN = os.path.join(PASTA, "token_celular.txt")

ESTATICOS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/manifest.json": ("manifest.json", "application/manifest+json"),
    "/icone-192.png": ("icone-192.png", "image/png"),
    "/icone-512.png": ("icone-512.png", "image/png"),
}


def carregar_token():
    """Lê o token do arquivo. Se não existir, cria um novo."""
    try:
        with open(ARQ_TOKEN, "r", encoding="utf-8") as f:
            t = f.read().strip()
        if t:
            return t
    except OSError:
        pass
    t = secrets.token_urlsafe(9)
    with open(ARQ_TOKEN, "w", encoding="utf-8") as f:
        f.write(t)
    return t


def detectar_ip():
    """Acha o endereço 100.x.x.x do Tailscale neste PC."""
    if IP_TAILSCALE:
        return IP_TAILSCALE
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for exe in ("tailscale", r"C:\Program Files\Tailscale\tailscale.exe"):
        try:
            r = subprocess.run([exe, "ip", "-4"], capture_output=True, text=True,
                               timeout=5, creationflags=flags)
            linhas = r.stdout.strip().splitlines()
            if linhas and linhas[0].strip().startswith("100."):
                return linhas[0].strip()
        except Exception:
            pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            p = ip.split(".")
            if p[0] == "100" and 64 <= int(p[1]) <= 127:
                return ip
    except Exception:
        pass
    return ""


def extensao(tipo):
    tipo = (tipo or "").lower()
    if "mp4" in tipo or "aac" in tipo or "m4a" in tipo:
        return ".mp4"
    if "ogg" in tipo:
        return ".ogg"
    if "wav" in tipo:
        return ".wav"
    return ".webm"


def criar_handler(app, token):
    downloads_pendentes = {}
    downloads_lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        server_version = "Jarvis"

        def log_message(self, *args):
            pass

        def _json(self, codigo, dados):
            corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(corpo)

        def _autorizado(self):
            enviado = self.headers.get("X-Token", "")
            ok = hmac.compare_digest(enviado.encode("utf-8"), token.encode("utf-8"))
            if not ok:
                time.sleep(1)           # atrapalha quem tenta adivinhar
            return ok

        def do_GET(self):
            caminho = self.path.split("?")[0]
            if caminho in ESTATICOS:
                nome, tipo = ESTATICOS[caminho]
                try:
                    with open(os.path.join(PASTA_WEB, nome), "rb") as f:
                        corpo = f.read()
                except OSError:
                    self._json(404, {"erro": "arquivo da página não encontrado (pasta web)"})
                    return
                self.send_response(200)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(corpo)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(corpo)
            elif caminho == "/api/ping":
                if not self._autorizado():
                    self._json(401, {"erro": "token"})
                    return
                self._json(200, {"ok": True, "pc_ocupado": bool(app.ocupado),
                                 "whisper_pronto": app.stt is not None})
            else:
                self._json(404, {"erro": "não encontrado"})

        def do_POST(self):
            caminho = self.path.split("?")[0]
            if not caminho.startswith("/api/"):
                self._json(404, {"erro": "não encontrado"})
                return
            if not self._autorizado():
                self._json(401, {"erro": "token"})
                return
            try:
                tamanho = int(self.headers.get("Content-Length", "0") or 0)
            except ValueError:
                tamanho = 0
            if tamanho <= 0:
                self._json(400, {"erro": "corpo vazio"})
                return
            if tamanho > TAMANHO_MAX:
                self._json(413, {"erro": "arquivo grande demais"})
                return
            corpo = self.rfile.read(tamanho)
            try:
                if caminho == "/api/transcrever":
                    self._transcrever(corpo)
                elif caminho == "/api/confirmar":
                    self._transcrever(corpo, confirmar=True)
                elif caminho == "/api/falar":
                    self._falar(corpo)
                elif caminho == "/api/perguntar":
                    self._perguntar(corpo)
                elif caminho == "/api/baixar":
                    self._baixar(corpo)
                else:
                    self._json(404, {"erro": "não encontrado"})
            except Exception as e:
                self._json(500, {"erro": f"erro no PC: {e}"})

        def _transcrever(self, corpo, confirmar=False):
            """confirmar=True: é a resposta de 'posso enviar?'. Devolve também sim/nao/indefinido."""
            ext = extensao(self.headers.get("Content-Type", ""))
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
            try:
                tmp.write(corpo)
                tmp.close()
                # resposta curta (sim/não) não passa pelo filtro de voz, igual ao PC
                estado, texto = app.remoto_transcrever(tmp.name, vad=not confirmar)
            finally:
                try:
                    os.remove(tmp.name)
                except OSError:
                    pass
            if estado == "ok":
                if confirmar:
                    decisao = interpretar_resposta(texto)
                    resposta = "sim" if decisao is True else "nao" if decisao is False else "indefinido"
                    self._json(200, {"texto": texto, "resposta": resposta})
                else:
                    self._json(200, {"texto": texto})
            elif estado == "ocupado":
                self._json(409, {"erro": "O PC está ocupado. Tente de novo em instantes."})
            else:
                self._json(503, {"erro": "O Jarvis ainda está carregando o Whisper."})

        def _falar(self, corpo):
            """Gera só a voz de uma frase (o celular usa para perguntar 'posso enviar?')."""
            try:
                dados = json.loads(corpo.decode("utf-8"))
                texto = str(dados.get("texto", "")).strip()
            except Exception:
                self._json(400, {"erro": "pedido inválido"})
                return
            if not texto:
                self._json(400, {"erro": "texto vazio"})
                return
            estado, mensagem, audio = app.remoto_falar(texto[:400])
            if estado == "ok":
                self._json(200, {"audio": base64.b64encode(audio).decode("ascii")})
            elif estado == "ocupado":
                self._json(409, {"erro": "O PC está ocupado. Tente de novo em instantes."})
            else:
                self._json(500, {"erro": mensagem or "erro desconhecido"})

        def _perguntar(self, corpo):
            try:
                dados = json.loads(corpo.decode("utf-8"))
                texto = str(dados.get("texto", "")).strip()
            except Exception:
                self._json(400, {"erro": "pedido inválido"})
                return
            if not texto:
                self._json(400, {"erro": "texto vazio"})
                return
            texto = texto[:500]
            estado, resposta, audio, caminho = app.remoto_perguntar(texto)
            if estado == "ok":
                dados = {"resposta": resposta,
                         "audio": base64.b64encode(audio).decode("ascii")}
                if caminho is not None:
                    arquivo = Path(caminho).resolve()
                    pasta = Path(criador.PASTA_SAIDA).resolve()
                    if (arquivo.parent != pasta or arquivo.suffix.lower() != ".py"
                            or not arquivo.is_file() or arquivo.stat().st_size > 2 * 1024 * 1024):
                        raise ValueError("arquivo Python fora da pasta permitida ou grande demais")
                    agora = time.monotonic()
                    with downloads_lock:
                        for chave, item in list(downloads_pendentes.items()):
                            if item[1] <= agora:
                                downloads_pendentes.pop(chave, None)
                        identificador = secrets.token_urlsafe(24)
                        downloads_pendentes[identificador] = (arquivo, agora + 600)
                    dados["arquivo"] = {"id": identificador, "nome": arquivo.name}
                self._json(200, dados)
            elif estado == "cancelado":
                self._json(200, {"cancelado": True})
            elif estado == "ocupado":
                self._json(409, {"erro": "O PC está ocupado. Tente de novo em instantes."})
            else:
                self._json(500, {"erro": resposta or "erro desconhecido"})

        def _baixar(self, corpo):
            try:
                dados = json.loads(corpo.decode("utf-8"))
                identificador = str(dados.get("id", ""))
            except Exception:
                self._json(400, {"erro": "pedido de download inválido"})
                return
            if dados.get("cancelar") is True:
                with downloads_lock:
                    downloads_pendentes.pop(identificador, None)
                self._json(200, {"ok": True})
                return
            agora = time.monotonic()
            with downloads_lock:
                item = downloads_pendentes.pop(identificador, None)
            if not item or item[1] <= agora:
                self._json(404, {"erro": "Esse download expirou. Peça o arquivo de novo."})
                return
            arquivo = item[0].resolve()
            pasta = Path(criador.PASTA_SAIDA).resolve()
            if (arquivo.parent != pasta or arquivo.suffix.lower() != ".py"
                    or not arquivo.is_file() or arquivo.stat().st_size > 2 * 1024 * 1024):
                self._json(404, {"erro": "arquivo indisponível"})
                return
            with arquivo.open("rb") as f:
                conteudo = f.read(2 * 1024 * 1024 + 1)
            if len(conteudo) > 2 * 1024 * 1024:
                self._json(413, {"erro": "arquivo grande demais"})
                return
            nome = quote(arquivo.name, safe="")
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(conteudo)))
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + nome)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(conteudo)

    return Handler


def iniciar(app):
    """Liga o servidor (só em 127.0.0.1 e no IP do Tailscale). Devolve um resumo."""
    token = carregar_token()
    ip = detectar_ip()
    hosts = ["127.0.0.1"] + ([ip] if ip else [])
    handler = criar_handler(app, token)
    ativos, erros = [], []
    for h in hosts:
        try:
            srv = ThreadingHTTPServer((h, PORTA), handler)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            ativos.append(h)
        except OSError as e:
            erros.append(f"{h}: {e}")
    return {"token": token, "ip": ip, "porta": PORTA, "ativos": ativos, "erros": erros}
