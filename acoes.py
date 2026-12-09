import os, re, unicodedata, webbrowser

# ---------- SUA LISTA (edite à vontade) ----------
# nome que você fala -> programa ou caminho completo
# troque os caminhos dos programas para o do seu computador
PROGRAMAS = {
    "bloco de notas": "notepad.exe",
    "calculadora": "calc.exe",
    "paint": "mspaint.exe",
    "gerenciador de tarefas": "taskmgr.exe",
    "prompt de comando": "cmd.exe",
    "explorador de arquivos": "explorer.exe",
    "navegador": r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    "brave": r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    "steam": "steam://open/main",
    "spotify": r"C:\Users\Marcos_e_Lucas\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Brave Apps\Spotify.lnk",
    "minecraft": r"C:\Users\Marcos_e_Lucas\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\SKlauncher",
    "discord": r"C:\Users\Marcos_e_Lucas\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Brave Apps\Discord.lnk",
    "vscode": r"C:\Users\Marcos_e_Lucas\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Visual Studio Code\Visual Studio Code.lnk",
    "github": r"C:\Users\Marcos_e_Lucas\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Brave Apps\GitHub.lnk",
}

SITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "github": "https://github.com",
}
# --------------------------------------------------

VERBOS = ("abr", "inici", "execute", "lança")  # abre, abra, abrir, inicia, executa, lança


def normalizar(texto):
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]", " ", texto)


def tentar_acao(texto):
    """Devolve a frase de resposta se executou uma ação, ou None se não era um pedido."""
    t = normalizar(texto)
    palavras = t.split()
    if not any(p.startswith(VERBOS) for p in palavras):
        return None

    # procura primeiro os nomes mais longos ("gerenciador de tarefas" antes de "tarefas")
    for nome in sorted(SITES, key=len, reverse=True):
        if normalizar(nome) in t:
            webbrowser.open(SITES[nome])
            return f"Abrindo o {nome}."

    for nome in sorted(PROGRAMAS, key=len, reverse=True):
        if normalizar(nome) in t:
            try:
                os.startfile(PROGRAMAS[nome])
                return f"Abrindo {nome}."
            except Exception:
                return f"Não consegui abrir {nome}. Confira o caminho na lista."

    return "Não encontrei esse programa na minha lista."