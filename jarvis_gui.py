from acoes import tentar_acao
import os, queue, subprocess, threading, time
from datetime import datetime
import requests, winsound
import customtkinter as ctk
import sounddevice as sd
from faster_whisper import WhisperModel

# ---------- CONFIGURAÇÕES ----------
MODELO_IA = "llama3.2:3b"
VOZ = "pt_BR-cadu-medium.onnx"
WHISPER = "base"
SEGUNDOS = 6
FS = 16000
# -----------------------------------

os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

AZUL = "#1f9fff"
CORES_STATUS = {
    "Carregando...": "#888888",
    "Pronto": AZUL,
    "Prepare-se...": "#f5c542",
    "Ouvindo... fale agora": "#3ddc84",
    "Pensando...": "#ff9f43",
    "Falando...": "#00e5ff",
    "Erro": "#ff5c5c",
}


def prompt_sistema():
    hoje = datetime.now().strftime("%d/%m/%Y")
    return ("Você é o Jarvis, um assistente pessoal. Responda sempre em português do Brasil, "
            "de forma curta e direta, em no máximo 2 frases. "
            "Não use emojis, asteriscos nem listas. "
            f"A data de hoje é {hoje}. "
            "Se não tiver certeza de algo, diga que não sabe.")


class JarvisApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.title("Jarvis")
        self.geometry("620x720")
        self.minsize(480, 560)

        self.fila = queue.Queue()
        self.ocupado = True
        self.stt = None
        self.historico = [{"role": "system", "content": prompt_sistema()}]

        # --- Estado ---
        self.lbl_status = ctk.CTkLabel(self, text="Carregando...",
                                       font=ctk.CTkFont(size=22, weight="bold"),
                                       text_color=CORES_STATUS["Carregando..."])
        self.lbl_status.pack(pady=(20, 5))

        # --- Conversa ---
        self.chat = ctk.CTkTextbox(self, wrap="word", font=ctk.CTkFont(size=15),
                                   state="disabled")
        self.chat.pack(fill="both", expand=True, padx=20, pady=10)
        self.chat.tag_config("voce", foreground="#9ad1ff")
        self.chat.tag_config("jarvis", foreground="#ffffff")
        self.chat.tag_config("sistema", foreground="#ff9f9f")

        # --- Botão falar ---
        self.btn_falar = ctk.CTkButton(self, text="FALAR", height=60,
                                       font=ctk.CTkFont(size=20, weight="bold"),
                                       fg_color=AZUL, hover_color="#0f7acc",
                                       command=self.clicou_falar, state="disabled")
        self.btn_falar.pack(fill="x", padx=20, pady=5)

        # --- Campo de texto ---
        linha = ctk.CTkFrame(self, fg_color="transparent")
        linha.pack(fill="x", padx=20, pady=(5, 5))
        self.entrada = ctk.CTkEntry(linha, placeholder_text="Ou digite aqui e aperte Enter...",
                                    height=40)
        self.entrada.pack(side="left", fill="x", expand=True)
        self.entrada.bind("<Return>", lambda e: self.clicou_enviar())
        self.btn_enviar = ctk.CTkButton(linha, text="Enviar", width=80, height=40,
                                        command=self.clicou_enviar, state="disabled")
        self.btn_enviar.pack(side="left", padx=(8, 0))

        self.btn_limpar = ctk.CTkButton(self, text="Limpar conversa", height=32,
                                        fg_color="#2b2b2b", hover_color="#3a3a3a",
                                        command=self.limpar)
        self.btn_limpar.pack(pady=(5, 15))

        self.after(100, self.processar_fila)
        threading.Thread(target=self.carregar_whisper, daemon=True).start()

    # ---------- Interface (sempre na thread principal) ----------
    def processar_fila(self):
        try:
            while True:
                tipo, a, b = self.fila.get_nowait()
                if tipo == "status":
                    self.lbl_status.configure(text=a, text_color=CORES_STATUS.get(a, AZUL))
                elif tipo == "chat":
                    self.escrever(a, b)
                elif tipo == "livre":
                    self.ocupado = not a
                    estado = "normal" if a else "disabled"
                    self.btn_falar.configure(state=estado)
                    self.btn_enviar.configure(state=estado)
        except queue.Empty:
            pass
        self.after(100, self.processar_fila)

    def escrever(self, quem, texto):
        nomes = {"voce": "Você", "jarvis": "Jarvis", "sistema": "Aviso"}
        self.chat.configure(state="normal")
        self.chat.insert("end", f"{nomes[quem]}: {texto}\n\n", quem)
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def limpar(self):
        self.chat.configure(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.configure(state="disabled")
        self.historico = [{"role": "system", "content": prompt_sistema()}]

    def clicou_falar(self):
        if self.ocupado:
            return
        self.fila.put(("livre", False, None))
        threading.Thread(target=self.fluxo_voz, daemon=True).start()

    def clicou_enviar(self):
        texto = self.entrada.get().strip()
        if self.ocupado or not texto:
            return
        self.entrada.delete(0, "end")
        self.fila.put(("livre", False, None))
        threading.Thread(target=self.fluxo_texto, args=(texto,), daemon=True).start()

    # ---------- Trabalho pesado (thread separada) ----------
    def carregar_whisper(self):
        try:
            self.stt = WhisperModel(WHISPER, device="cpu", compute_type="int8")
            self.fila.put(("status", "Pronto", None))
            self.fila.put(("livre", True, None))
        except Exception as e:
            self.fila.put(("status", "Erro", None))
            self.fila.put(("chat", "sistema", f"Falha ao carregar o Whisper: {e}"))

    def fluxo_voz(self):
        try:
            self.fila.put(("status", "Prepare-se...", None))
            time.sleep(0.5)  # evita perder a primeira palavra
            self.fila.put(("status", "Ouvindo... fale agora", None))
            audio = sd.rec(int(SEGUNDOS * FS), samplerate=FS, channels=1, dtype="float32")
            sd.wait()
            self.fila.put(("status", "Pensando...", None))
            segs, _ = self.stt.transcribe(audio.flatten(), language="pt", vad_filter=True)
            pergunta = " ".join(s.text for s in segs).strip()
            if not pergunta:
                self.fila.put(("chat", "sistema", "Não ouvi nada, tente de novo."))
                self.finalizar()
                return
            self.responder(pergunta)
        except Exception as e:
            self.fila.put(("chat", "sistema", f"Erro: {e}"))
            self.finalizar()

    def fluxo_texto(self, pergunta):
        try:
            self.responder(pergunta)
        except Exception as e:
            self.fila.put(("chat", "sistema", f"Erro: {e}"))
            self.finalizar()

    def responder(self, pergunta):
    	self.fila.put(("chat", "voce", pergunta))
    	resposta = tentar_acao(pergunta)          # primeiro: é um pedido de abrir algo?
    	if resposta is None:                      # não era, então vai para o Llama
        	self.fila.put(("status", "Pensando...", None))
        	resposta = self.pensar(pergunta)
    	self.fila.put(("chat", "jarvis", resposta))
    	self.fila.put(("status", "Falando...", None))
    	self.falar(resposta)
    	self.finalizar()

    def finalizar(self):
        self.fila.put(("status", "Pronto", None))
        self.fila.put(("livre", True, None))

    def pensar(self, texto):
        self.historico.append({"role": "user", "content": texto})
        try:
            r = requests.post("http://localhost:11434/api/chat", json={
                "model": MODELO_IA, "messages": self.historico,
                "stream": False, "keep_alive": "10m"}, timeout=180).json()
            resposta = r["message"]["content"]
        except Exception:
            self.historico.pop()
            return "Não consegui falar com o Ollama. Confira se ele está aberto."
        self.historico.append({"role": "assistant", "content": resposta})
        if len(self.historico) > 11:
            del self.historico[1:3]
        return resposta

    def falar(self, texto):
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        subprocess.run(["python", "-m", "piper", "--model", VOZ,
                        "--output_file", "fala.wav"],
                       input=texto.encode("utf-8"), env=env, check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        winsound.PlaySound("fala.wav", winsound.SND_FILENAME)


if __name__ == "__main__":
    JarvisApp().mainloop()