"""Criação de arquivos pelo Jarvis.

Exemplos que ele entende:
    "crie um arquivo de texto chamado lista de compras com leite, pão e ovos"
    "crie um documento sobre a história do café"        (o Llama escreve o texto)
    "escreva um poema sobre o mar e salve em um arquivo"
    "salve a última resposta em um arquivo"
    "salve a nossa conversa em um arquivo"
    "crie uma planilha chamada gastos com as colunas data, descrição e valor"
    "crie um script python chamado soma que soma dois números"       (.py)
    "crie um jar chamado ola com um programa java que mostra olá"    (.jar)

Regras de segurança:
  * os arquivos novos vão sempre para PASTA_SAIDA (por padrão Documentos\\Jarvis);
  * nunca sobrescreve: se o nome já existe, vira "nome (2)";
  * cria txt, md, csv, json, docx, xlsx, py e jar. Não cria .bat, .ps1, .exe e parecidos;
  * o Jarvis NUNCA executa o que criou (.py e .jar só são gravados/compilados);
  * o nome é limpo: sem pastas, sem caracteres proibidos do Windows.
Word e Excel usam python-docx e openpyxl (pip install python-docx openpyxl).
O .jar precisa do JDK (javac) instalado no PC; sem ele, o Jarvis salva o .java.
"""
import ast
import csv
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path

# ---------- AJUSTES ----------
MAX_CHARS = 200000
# -----------------------------


def _pasta_padrao():
    bases = [Path.home()]
    for var in ("OneDrive", "OneDriveConsumer"):
        valor = os.environ.get(var)
        if valor:
            bases.append(Path(valor))
    for base in bases:
        for nome in ("Documents", "Documentos"):
            if (base / nome).is_dir():
                return base / nome / "Jarvis"
    return Path.home() / "Jarvis"


PASTA_SAIDA = _pasta_padrao()

RESERVADOS = {"con", "prn", "aux", "nul"} | {"com%d" % i for i in range(1, 10)} \
    | {"lpt%d" % i for i in range(1, 10)}
EXTENSOES = {"txt": ".txt", "md": ".md", "csv": ".csv", "json": ".json",
             "docx": ".docx", "xlsx": ".xlsx", "py": ".py", "jar": ".jar"}
FORMATOS_CODIGO = ("py", "jar")

# Palavras que não ajudam a dar nome nem a descrever o texto.
STOP = set("""
crie criar cria gere gerar faca fazer escreva escrever redija redigir monte montar
elabore elaborar prepare preparar salve salvar grave gravar guarde guardar exporte
exportar arquivo arquivos documento documentos planilha planilhas txt docx xlsx csv
markdown md json word excel texto um uma uns umas o a os as de do da dos das em no
na num numa para pra por favor voce pode poderia quero preciso gostaria com que e ai
agora la pasta jarvis chamado chamada nome isso sobre respeito python script java jar py programa
""".split())


def _plano(texto):
    """Minúsculas e sem acento, mantendo o MESMO tamanho (para cortar o texto original)."""
    saida = []
    for ch in texto:
        d = unicodedata.normalize("NFD", ch)
        b = "".join(c for c in d if unicodedata.category(c) != "Mn").lower()
        saida.append(b if len(b) == 1 else ch)
    return "".join(saida)


RE_VERBO_CRIAR = re.compile(
    r"\b(?:crie|criar|cria|gere|gerar|faca|fazer|escreva|escrever|redija|redigir|"
    r"monte|montar|elabore|elaborar|prepare|preparar)\b")
RE_VERBO_SALVAR = re.compile(
    r"\b(?:salve|salvar|grave|gravar|guarde|guardar|exporte|exportar)\b")
RE_ALVO = re.compile(r"\b(?:arquivos?|documentos?|planilhas?|txt|docx|xlsx|csv|markdown)\b")
RE_PY = re.compile(r"\b(?:python|py|scripts?)\b")
RE_NAO_SUPORTADO = re.compile(
    r"\b(?:bat|batch|ps1|powershell|exe|vbs|msi|dll|reg|lnk|sh|js|javascript|html|css|php)\b")
RE_PERGUNTA = re.compile(r"^(?:como|qual|quais|onde|quando|por que|porque|o que|quem|que)\b")
RE_ULTIMA = re.compile(
    r"\b(?:isso|essa resposta|esta resposta|a resposta|ultima resposta|resposta anterior|"
    r"o que voce (?:disse|falou)|o texto acima)\b")
RE_CONVERSA = re.compile(r"\b(?:a conversa|nossa conversa|essa conversa|a nossa conversa|o chat)\b")
RE_NOME_ASPAS = re.compile(
    r"\b(?:chamad[oa]|nome|intitulad[oa]|nomead[oa])\s*[:,]?\s*[\"“'«]([^\"”'»]{1,80})[\"”'»]")
RE_NOME = re.compile(
    r"\b(?:chamad[oa]|com o nome|com nome|de nome|intitulad[oa]|nomead[oa])\s+"
    r"(?P<nome>(?:[^,;:\"“”.]|\.(?=\S))+?)"        # ponto só vale dentro do nome ("teste.bat")
    r"(?=\s+(?:com|contendo|que|sobre|escrito|dizendo|para|onde|"
    r"e\s+(?:escreva|salve|coloque|grave|guarde))\b|[,;:]|\.(?=\s|$)|$)")
RE_LITERAL = re.compile(
    r"\b(?:com o texto|com o conteudo|com a frase|com a mensagem|com o seguinte|"
    r"contendo|escrito|escrevendo|dizendo)\b\s*[:,]?\s*(?P<c>.+)$", re.S)
RE_COLUNAS = re.compile(r"\b(?:colunas?|campos|cabecalhos?)\b\s*[:,]?\s*(?P<c>.+)$", re.S)
RE_COM = re.compile(r"\bcom\s+(?P<c>.+)$", re.S)
RE_ARTIGO = re.compile(r"^(?:um|uma|uns|umas|o|a|os|as|meu|minha|seu|sua|este|esse|esta|essa|varios|varias)\b")
RE_TOPICO = re.compile(r"\bsobre\b|\ba respeito de\b")
RE_SALVE_FINAL = re.compile(r"[,;]?\s*(?:e|depois)?\s*(?:salve|salvar|grave|gravar|guarde|guardar|coloque)\b.*$", re.S)


def _formato_codigo(n):
    """'jar', 'py' ou None. 'java' sozinho pode ser café, então exige contexto de programa."""
    if re.search(r"\bjar\b", n) or (re.search(r"\bjava\b", n)
                                    and re.search(r"\b(?:programa|codigo|classe|aplicativo|arquivo)\b", n)):
        return "jar"
    if RE_PY.search(n):
        return "py"
    return None


def parece_pedido(texto):
    """Verificação rápida (usada para bloquear no celular)."""
    n = _plano(texto).strip()
    if RE_PERGUNTA.search(n):
        return False
    return bool((RE_VERBO_CRIAR.search(n) or RE_VERBO_SALVAR.search(n))
                and (RE_ALVO.search(n) or _formato_codigo(n)))


def _tem_lib(nome):
    return importlib.util.find_spec(nome) is not None


def _formato(n):
    codigo = _formato_codigo(n)
    if codigo:
        return codigo
    if re.search(r"\bcsv\b", n):
        return "csv"
    if re.search(r"\b(?:planilhas?|excel|xlsx)\b", n):
        return "xlsx"
    if re.search(r"\b(?:docx|word)\b", n):
        return "docx"
    if re.search(r"\b(?:markdown|md)\b", n):
        return "md"
    if re.search(r"\bjson\b", n):
        return "json"
    if re.search(r"\b(?:txt|bloco de notas|arquivo de texto|documento de texto|texto simples)\b", n):
        return "txt"
    if re.search(r"\bdocumentos?\b", n):
        return "docx"
    return "txt"


def _palavras(texto):
    """[(original, normalizada)] de cada palavra."""
    return [(m.group(0), _plano(m.group(0))) for m in re.finditer(r"\w+", texto)]


def _limpar_literal(c):
    c = c.strip()
    if len(c) >= 2 and c[0] in "\"“'«" and c[-1] in "\"”'»":
        c = c[1:-1].strip()
    return c.strip()


def _nome_da_frase(texto, n):
    """Nome pedido explicitamente ('chamado X'). Devolve (nome, trecho_para_apagar) ou (None, None)."""
    m = RE_NOME_ASPAS.search(n)
    if m:
        return texto[m.start(1):m.end(1)].strip(), (m.start(), m.end())
    m = RE_NOME.search(n)
    if m:
        return texto[m.start("nome"):m.end("nome")].strip(), (m.start(), m.end("nome"))
    return None, None


def _nome_automatico(texto, usar_ia):
    """Nome a partir das palavras que importam da frase (ex.: 'poema sobre o mar')."""
    pal = _palavras(texto)
    uteis = [i for i, (_, n) in enumerate(pal) if n not in STOP]
    if not uteis:
        return ""
    ini = uteis[0]
    fim = min(uteis[-1], ini + 5) if usar_ia else min(uteis[-1], ini + 3)
    return " ".join(p[0] for p in pal[ini:fim + 1])


def _carimbo():
    return datetime.now().strftime("%Y-%m-%d_%H%M")


def interpretar(texto, historico=None):
    """Devolve None se não for pedido de arquivo. Senão um dict:
    {'acao': 'erro', 'texto': ...}  ou
    {'acao': 'criar', 'formato', 'nome', 'conteudo', 'ia', 'colunas', 'aviso'}
    'ia' é o pedido que o Llama deve escrever (quando o conteúdo ainda não existe)."""
    n = _plano(texto)
    if RE_PERGUNTA.search(n.strip()):
        return None
    cria = bool(RE_VERBO_CRIAR.search(n))
    salva = bool(RE_VERBO_SALVAR.search(n))
    if not (cria or salva) or not (RE_ALVO.search(n) or _formato_codigo(n)):
        return None

    formato = _formato(n)
    nome, trecho = _nome_da_frase(texto, n)
    n2 = n
    if trecho:
        n2 = n[:trecho[0]] + " " * (trecho[1] - trecho[0]) + n[trecho[1]:]
    cabeca = re.split(r"\b(?:com|contendo|dizendo|escrito|escrevendo|que|sobre)\b", n2, maxsplit=1)[0]
    if cria and RE_NAO_SUPORTADO.search(cabeca):
        return {"acao": "erro", "texto": "Esse tipo de arquivo eu não crio, por segurança. "
                "Eu crio txt, md, csv, json, Word, Excel, Python (.py) e Java (.jar)."}

    plano = {"acao": "criar", "formato": formato, "nome": nome, "conteudo": None,
             "ia": None, "colunas": None, "aviso": ""}

    # 1) salvar a resposta anterior ou a conversa
    if salva:
        msgs = [m for m in (historico or []) if m.get("role") in ("user", "assistant")]
        if RE_CONVERSA.search(n2):
            if not msgs:
                return {"acao": "erro", "texto": "Ainda não temos uma conversa para salvar."}
            linhas = [("Você: " if m["role"] == "user" else "Jarvis: ") + m["content"].strip()
                      for m in msgs]
            plano["conteudo"] = "\n\n".join(linhas)
            plano["nome"] = nome or "conversa " + _carimbo()
            return plano
        if RE_ULTIMA.search(n2):
            respostas = [m["content"] for m in msgs if m["role"] == "assistant"]
            if not respostas:
                return {"acao": "erro", "texto": "Ainda não tenho uma resposta para salvar."}
            plano["conteudo"] = respostas[-1].strip()
            plano["nome"] = nome or "resposta " + _carimbo()
            return plano

    # 2) colunas de planilha
    m = RE_COLUNAS.search(n2)
    if m and formato in ("csv", "xlsx"):
        c = texto[m.start("c"):m.end("c")].strip(" .")
        cols = [x.strip() for x in re.split(r"\s*(?:,|;|\s+e\s+)\s*", c, flags=re.I) if x.strip()]
        if cols:
            plano["colunas"] = cols[:30]
            plano["nome"] = nome or _nome_automatico(texto[:m.start()], False) or "planilha " + _carimbo()
            return plano

    # 3) texto dito por você
    literal = None
    m = RE_LITERAL.search(n2)
    if m:
        literal = _limpar_literal(texto[m.start("c"):m.end("c")])
    else:
        m = RE_COM.search(n2)
        if m and not RE_TOPICO.search(n2):
            c = texto[m.start("c"):m.end("c")]
            if not RE_ARTIGO.search(_plano(c).strip()):
                literal = _limpar_literal(c)
    if literal:
        codigo = formato in FORMATOS_CODIGO
        if codigo:
            plano["conteudo"] = literal
            plano["nome"] = nome or _nome_automatico(texto[:m.start()], False) or "codigo " + _carimbo()
            return plano
        if re.search(r"\blista\b", n) and len(literal) < 160:
            itens = [x.strip(" .") for x in re.split(r"\s*(?:,|;|\s+e\s+)\s*", literal) if x.strip(" .")]
            if len(itens) >= 2:
                literal = "\n".join("- " + i[:1].upper() + i[1:] for i in itens)
        if formato in ("csv", "xlsx"):
            itens = [x.strip(" .") for x in re.split(r"\s*(?:,|;|\s+e\s+)\s*", literal) if x.strip(" .")]
            plano["conteudo"] = "\n".join(itens)
        else:
            plano["conteudo"] = literal[:1].upper() + literal[1:]
        plano["nome"] = nome or _nome_automatico(texto[:m.start()], False) or \
            " ".join(literal.split()[:4]) or "arquivo " + _carimbo()
        return plano

    if salva and not cria:
        return None         # "salve o arquivo": não há nada para salvar

    # 4) o Llama escreve, ou arquivo vazio
    cortada = texto
    mf = RE_SALVE_FINAL.search(n)
    if mf and mf.start() > 3:
        cortada = texto[:mf.start()]
    uteis = [p for p in _palavras(cortada) if p[1] not in STOP]
    if trecho:
        uteis = [p for p in uteis if p[0].lower() not in _plano(nome or "").split()]
    if len(uteis) >= 2 or (RE_TOPICO.search(n) and len(uteis) >= 1):
        if formato in ("csv", "xlsx"):
            return {"acao": "erro", "texto": "Em planilhas eu crio só a estrutura. Diga as colunas, "
                    "por exemplo: crie uma planilha chamada gastos com as colunas data, descrição e valor."}
        plano["ia"] = cortada.strip()
        plano["nome"] = nome or _nome_automatico(cortada, True) or "texto " + _carimbo()
        return plano
    if formato == "jar":
        return {"acao": "erro", "texto": "Diga o que o programa Java deve fazer. Por exemplo: crie um "
                "jar chamado ola com um programa java que mostra olá mundo."}
    plano["nome"] = nome or (uteis[0][0] if len(uteis) == 1 else "arquivo " + _carimbo())
    return plano


# ---------- Nome e caminho ----------
def nome_seguro(nome):
    nome = unicodedata.normalize("NFC", nome or "")
    nome = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", nome)
    nome = re.sub(r"\s+", " ", nome).strip(" .")
    nome = nome[:60].strip(" .")
    if not nome:
        nome = "arquivo"
    if nome.split(".")[0].lower() in RESERVADOS:
        nome = "_" + nome
    return nome


def _caminho_livre(pasta, nome, ext):
    candidato = pasta / (nome + ext)
    n = 2
    while candidato.exists():
        candidato = pasta / ("%s (%d)%s" % (nome, n, ext))
        n += 1
    return candidato


# ---------- Escrita ----------
def _celula_segura(valor):
    """Evita que o Excel trate um texto como fórmula (=, +, -, @)."""
    v = str(valor)
    return "'" + v if v[:1] in ("=", "+", "-", "@") else v


def _linhas(conteudo):
    return [l.strip() for l in (conteudo or "").splitlines() if l.strip()]


def _escrever_docx(caminho, titulo, conteudo):
    from docx import Document
    doc = Document()
    doc.core_properties.title = titulo
    for linha in (conteudo or "").splitlines():
        t = linha.rstrip()
        if not t.strip():
            continue
        if t.startswith("## "):
            doc.add_heading(t[3:].strip(), level=2)
        elif t.startswith("# "):
            doc.add_heading(t[2:].strip(), level=1)
        elif t.lstrip().startswith(("- ", "* ")):
            doc.add_paragraph(t.lstrip()[2:].strip(), style="List Bullet")
        else:
            doc.add_paragraph(t.strip())
    if not (conteudo or "").strip():
        doc.add_paragraph("")
    doc.save(str(caminho))


def _escrever_xlsx(caminho, colunas, itens):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Planilha1"
    linhas = []
    if colunas:
        linhas.append((list(colunas), True))
    for i in itens:
        linhas.append(([i], False))
    for valores, negrito in linhas:
        ws.append([""] * len(valores))
        r = ws.max_row
        for c, v in enumerate(valores, start=1):
            cel = ws.cell(row=r, column=c)
            cel.value = str(v)
            cel.data_type = "s"              # sempre texto, nunca fórmula
            if negrito:
                cel.font = Font(bold=True)
    largura = max(len(colunas or []), 1)
    for i in range(largura):
        ws.column_dimensions[chr(ord("A") + i)].width = 24
    wb.save(str(caminho))


def _escrever_csv(caminho, colunas, itens):
    with open(str(caminho), "x", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\r\n")
        if colunas:
            w.writerow([_celula_segura(c) for c in colunas])
        for i in itens:
            w.writerow([_celula_segura(i)])


def limpar_resposta_ia(texto):
    """Tira a frase de apresentação e as cercas de código que o modelo às vezes coloca."""
    t = (texto or "").strip()
    linhas = t.splitlines()
    if len(linhas) > 1 and re.match(r"^(?:claro|certo|aqui est[aá]|segue|ok)\b.*:\s*$", linhas[0], re.I):
        t = "\n".join(linhas[1:]).strip()
    t = re.sub(r"^```[a-zA-Z]*\s*\n?", "", t)
    t = re.sub(r"\n?```\s*$", "", t).strip()
    return t


def criar(plano, conteudo=None):
    """Cria o arquivo e devolve (caminho, aviso). Levanta OSError/ValueError em caso de problema."""
    formato = plano["formato"]
    aviso = plano.get("aviso", "")
    if formato == "docx" and not _tem_lib("docx"):
        formato = "txt"
        aviso = ("Não achei o python-docx, então salvei como texto (.txt). "
                 "Para Word, instale: pip install python-docx.")
    if formato == "xlsx" and not _tem_lib("openpyxl"):
        formato = "csv"
        aviso = ("Não achei o openpyxl, então salvei como CSV, que o Excel abre. "
                 "Para .xlsx, instale: pip install openpyxl.")

    texto = plano.get("conteudo") if conteudo is None else conteudo
    texto = (texto or "")
    if len(texto) > MAX_CHARS:
        texto = texto[:MAX_CHARS]
        aviso = (aviso + " Texto cortado em %d caracteres." % MAX_CHARS).strip()

    pasta = Path(PASTA_SAIDA)
    pasta.mkdir(parents=True, exist_ok=True)
    nome = nome_seguro(plano.get("nome"))
    if formato in FORMATOS_CODIGO:
        nome = nome.replace(" ", "_")
    if formato == "jar":
        resultado = _criar_jar(pasta, nome, texto, aviso)
        _atualizar_busca()
        return resultado
    ext = EXTENSOES[formato]
    caminho = _caminho_livre(pasta, nome, ext)
    if caminho.resolve().parent != pasta.resolve():
        raise ValueError("Caminho fora da pasta de saída.")

    if formato in ("txt", "md"):
        with open(str(caminho), "x", encoding="utf-8") as f:
            f.write(texto)
    elif formato == "py":
        codigo = texto.rstrip() + "\n" if texto.strip() else ""
        with open(str(caminho), "x", encoding="utf-8") as f:
            f.write(codigo)
        extra = _verificar_python(codigo)
        aviso = (aviso + " " + extra).strip() if extra else aviso
    elif formato == "json":
        try:
            dados = json.loads(texto)
        except ValueError:
            dados = {"texto": texto}
        with open(str(caminho), "x", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
    elif formato == "docx":
        _escrever_docx(caminho, nome, texto)
    elif formato == "xlsx":
        _escrever_xlsx(caminho, plano.get("colunas"), _linhas(texto))
    else:
        _escrever_csv(caminho, plano.get("colunas"), _linhas(texto))

    _atualizar_busca()
    return caminho, aviso


def _atualizar_busca():
    try:    # o arquivo novo precisa aparecer na busca por nome
        import documentos
        documentos._cache["dados"] = None
    except Exception:
        pass


# ---------- Código: Python e Java ----------
def _verificar_python(codigo):
    """Confere a sintaxe SEM executar o código. Devolve um aviso ou ''."""
    if not codigo.strip():
        return ""
    try:
        ast.parse(codigo)
        return ""
    except SyntaxError as e:
        return "Atenção: o código tem um erro de sintaxe na linha %s. Abra o arquivo e corrija." % (e.lineno or "?")
    except Exception:
        return ""


RE_CLASSE_PUB = re.compile(r"\bpublic\s+(?:final\s+|abstract\s+)*class\s+([A-Za-z_][A-Za-z0-9_]*)")
RE_CLASSE_QUALQUER = re.compile(r"\bclass\s+([A-Za-z_][A-Za-z0-9_]*)")
RE_PACOTE = re.compile(r"^\s*package\s+([A-Za-z0-9_.]+)\s*;", re.M)
RE_MAIN = re.compile(r"\bstatic\s+void\s+main\s*\(")


def _analisar_java(fonte):
    """(classe, pacote, tem_main). classe=None se não achar nenhuma."""
    m = RE_CLASSE_PUB.search(fonte) or RE_CLASSE_QUALQUER.search(fonte)
    p = RE_PACOTE.search(fonte)
    return (m.group(1) if m else None), (p.group(1) if p else ""), bool(RE_MAIN.search(fonte))


def _acha_javac():
    """Procura o compilador Java (JDK) no PATH, no JAVA_HOME e nas pastas comuns do Windows."""
    achado = shutil.which("javac")
    if achado:
        return achado
    exe = "javac.exe" if os.name == "nt" else "javac"
    home = os.environ.get("JAVA_HOME")
    if home and (Path(home) / "bin" / exe).exists():
        return str(Path(home) / "bin" / exe)
    for base in (r"C:\Program Files\Java", r"C:\Program Files\Eclipse Adoptium",
                 r"C:\Program Files\Microsoft", r"C:\Program Files\Zulu",
                 r"C:\Program Files\Amazon Corretto", r"C:\Program Files\BellSoft"):
        for p in sorted(Path(base).glob("*/bin/" + exe), reverse=True):
            return str(p)
    return None


def _linha_manifesto(chave, valor):
    """Linha do MANIFEST.MF (máx. 72 bytes por linha; o resto continua na linha seguinte)."""
    b = (chave + ": " + valor).encode("utf-8")
    partes = []
    while len(b) > 70:
        partes.append(b[:70])
        b = b[70:]
    partes.append(b)
    return b"\r\n ".join(partes) + b"\r\n"


def _criar_jar(pasta, nome, fonte, aviso):
    """Compila o código Java e empacota em um .jar executável.
    Se não der (sem JDK, erro de compilação), salva só o .java e explica. Devolve (caminho, aviso)."""
    classe, pacote, tem_main = _analisar_java(fonte)

    def salvar_fonte(nome_base, motivo):
        destino = _caminho_livre(pasta, nome_base, ".java")
        with open(str(destino), "x", encoding="utf-8") as f:
            f.write(fonte)
        return destino, (aviso + " " + motivo).strip()

    if not classe:
        return salvar_fonte(nome, "Não achei nenhuma classe Java no código, então salvei só o texto como .java.")
    javac = _acha_javac()
    if not javac:
        return salvar_fonte(classe, "Não encontrei o JDK (o compilador javac) neste PC, então salvei só o código-fonte. "
                            "Instale um JDK, por exemplo o Temurin, e peça de novo.")

    tmp = tempfile.mkdtemp(prefix="jarvis_jar_")
    try:
        src, out = Path(tmp) / "src", Path(tmp) / "out"
        src.mkdir()
        out.mkdir()
        arq = src / (classe + ".java")
        arq.write_text(fonte, encoding="utf-8")
        try:
            # -proc:none: nenhum processador de anotações roda; só compila, nada é executado
            r = subprocess.run([javac, "-encoding", "UTF-8", "-proc:none", "-d", str(out), str(arq)],
                               capture_output=True, encoding="utf-8", errors="replace", timeout=90, cwd=tmp,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            return salvar_fonte(classe, "A compilação demorou demais, então salvei só o código-fonte.")
        classes = sorted(out.rglob("*.class"))
        if r.returncode != 0 or not classes:
            erro = " ".join((r.stderr or r.stdout or "").split())[:240]
            return salvar_fonte(classe, "O código Java não compilou (%s). Salvei só o código-fonte para você corrigir." % erro)

        principal = (pacote + "." if pacote else "") + classe
        manifesto = b"Manifest-Version: 1.0\r\n"
        if tem_main:
            manifesto += _linha_manifesto("Main-Class", principal)
        manifesto += b"Created-By: Jarvis\r\n\r\n"
        destino = _caminho_livre(pasta, nome, ".jar")
        with zipfile.ZipFile(str(destino), "x", zipfile.ZIP_DEFLATED) as z:
            z.writestr("META-INF/MANIFEST.MF", manifesto)      # o manifesto vem primeiro
            for c in classes:
                z.write(str(c), c.relative_to(out).as_posix())
            z.writestr(classe + ".java", fonte)                 # o código-fonte vai junto, para consulta
        if not tem_main:
            aviso = (aviso + " Esse jar não tem método main, então não roda sozinho com java -jar.").strip()
        return destino, aviso
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def garantir_busca(documentos_mod):
    """Inclui a pasta de saída entre as pastas onde o Jarvis procura arquivos."""
    saida = os.path.normcase(str(PASTA_SAIDA))
    for p in documentos_mod.PASTAS_PERMITIDAS:
        base = os.path.normcase(str(p))
        if saida == base or saida.startswith(base + os.sep):
            return
    documentos_mod.PASTAS_PERMITIDAS.append(PASTA_SAIDA)
