"""Voz do Jarvis: gera o áudio com o Piper e deixa a voz mais grossa e mais lenta.

Três botões de ajuste (mexa só aqui):

  VOZ_GRAVIDADE  menor que 1 = voz mais grossa. Funciona como fita desacelerada:
                 baixa o tom e também deixa a fala um pouco mais lenta.
                 0.92 = leve | 0.88 = médio | 0.82 = bem grave | 1.0 = desliga
  VOZ_LENTIDADE  maior que 1 = fala mais devagar, sem mudar o tom (usa o Piper).
                 1.05 = leve | 1.15 = bem pausada | 1.0 = desliga
  REFORCO_GRAVES 0 a 0.5 = quanto de graves extras (voz mais "encorpada").
                 0.25 = médio | 0 = desliga

Velocidade total = VOZ_LENTIDADE / VOZ_GRAVIDADE.
Exemplo: 1.00 / 0.92 = 1.09, ou seja, cerca de 9% mais lenta que o normal.
"""
import os
import subprocess
import wave

import numpy as np

# ---------- AJUSTES ----------
VOZ_GRAVIDADE = 0.92
VOZ_LENTIDADE = 1.00
REFORCO_GRAVES = 0.15
# -----------------------------

_flag_lentidade = None    # o Jarvis descobre sozinho se é --length_scale ou --length-scale


def _piper(texto, modelo, caminho, lentidade):
    """Chama o Piper. Se a versão dele não aceitar o parâmetro de velocidade,
    gera a voz sem ele (o tom continua funcionando)."""
    global _flag_lentidade
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    base = ["python", "-m", "piper", "--model", modelo, "--output_file", caminho]
    janela = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    if lentidade == 1.0 or _flag_lentidade == "":
        opcoes = [None]
    elif _flag_lentidade:
        opcoes = [_flag_lentidade, None]
    else:
        opcoes = ["--length_scale", "--length-scale", None]

    ultimo = None
    for flag in opcoes:
        comando = list(base)
        if flag:
            comando += [flag, str(lentidade)]
        ultimo = subprocess.run(comando, input=texto.encode("utf-8"), env=env,
                                capture_output=True, creationflags=janela)
        if ultimo.returncode == 0:
            if lentidade != 1.0:
                _flag_lentidade = flag if flag else ""
            return
    erro = ultimo.stderr.decode("utf-8", errors="replace")[-300:]
    raise RuntimeError("O Piper falhou: " + erro)


def _ajustar_tom(caminho, gravidade, reforco):
    """Baixa o tom trocando a taxa de amostragem do .wav e reforça os graves."""
    if gravidade == 1.0 and reforco <= 0:
        return
    with wave.open(caminho, "rb") as w:
        params = w.getparams()
        dados = w.readframes(w.getnframes())
    if params.sampwidth != 2 or params.nchannels != 1:
        return                                  # formato inesperado: deixa como está
    x = np.frombuffer(dados, dtype=np.int16).astype(np.float32) / 32768.0
    if reforco > 0:
        janela = max(2, int(params.framerate / 550))
        baixos = np.convolve(x, np.ones(janela, dtype=np.float32) / janela, mode="same")
        x = x + reforco * baixos
        pico = float(np.max(np.abs(x))) if len(x) else 0.0
        if pico > 0.95:
            x = x / pico * 0.95
    saida = (x * 32767.0).astype(np.int16)
    taxa = int(round(params.framerate * gravidade))
    with wave.open(caminho, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(saida.tobytes())


def gerar_wav(texto, modelo, caminho, gravidade=None, lentidade=None, reforco=None):
    """Gera a fala em 'caminho' (.wav) já com tom e velocidade ajustados.
    Os três últimos parâmetros servem só para testes; no dia a dia valem os ajustes do topo."""
    gravidade = VOZ_GRAVIDADE if gravidade is None else gravidade
    lentidade = VOZ_LENTIDADE if lentidade is None else lentidade
    reforco = REFORCO_GRAVES if reforco is None else reforco
    _piper(texto, modelo, caminho, lentidade)
    _ajustar_tom(caminho, gravidade, reforco)
    return caminho
