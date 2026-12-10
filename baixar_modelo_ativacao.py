"""Baixa uma vez os modelos oficiais usados pela ativação Hey Jarvis."""
import hashlib
import os
import tempfile
import urllib.request


PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelos", "hey_jarvis")
ARQUIVOS = {
    "melspectrogram.onnx": (
        "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/melspectrogram.onnx",
        "ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f",
    ),
    "embedding_model.onnx": (
        "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/embedding_model.onnx",
        "70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f",
    ),
    "hey_jarvis_v0.1.onnx": (
        "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/hey_jarvis_v0.1.onnx",
        "94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb",
    ),
}


def baixar(nome, url, sha256):
    destino = os.path.join(PASTA, nome)
    os.makedirs(PASTA, exist_ok=True)
    if os.path.isfile(destino):
        with open(destino, "rb") as arquivo:
            atual = hashlib.sha256(arquivo.read()).hexdigest()
        if atual == sha256:
            print(f"Já está pronto: {nome}")
            return

    temporario = None
    try:
        with urllib.request.urlopen(url, timeout=60) as resposta:
            dados = resposta.read()
        recebido = hashlib.sha256(dados).hexdigest()
        if recebido != sha256:
            raise ValueError(f"A verificação SHA-256 falhou para {nome}.")
        fd, temporario = tempfile.mkstemp(prefix="modelo_", suffix=".tmp", dir=PASTA)
        with os.fdopen(fd, "wb") as arquivo:
            arquivo.write(dados)
        os.replace(temporario, destino)
        temporario = None
        print(f"Baixado e verificado: {nome}")
    finally:
        if temporario and os.path.exists(temporario):
            os.remove(temporario)


if __name__ == "__main__":
    for nome, (url, hash_esperado) in ARQUIVOS.items():
        baixar(nome, url, hash_esperado)
    print("Modelos prontos. Depois disso, a ativação funciona offline.")
