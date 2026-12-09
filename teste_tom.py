"""Toca a mesma frase com vários ajustes de voz, para você escolher de ouvido.

Rode:  python teste_tom.py
Depois copie os números da versão que preferir para o topo do voz_jarvis.py.
"""
import os
import time
import wave
import winsound

import voz_jarvis

PASTA = os.path.dirname(os.path.abspath(__file__))
MODELO = os.path.join(PASTA, "pt_BR-cadu-medium.onnx")   # a mesma voz do jarvis_gui.py
FRASE = ("Boa noite. Todos os sistemas estão online. "
         "Em que posso ajudar?")

# (nome, gravidade, lentidão, reforço de graves)
OPCOES = [
    ("1) original",            1.00, 1.00, 0.00),
    ("2) leve (padrão)",        0.92, 1.00, 0.15),
    ("3) médio",               0.88, 1.05, 0.25),
    ("4) grave e pausado",     0.84, 1.10, 0.30),
    ("5) bem grave e lento",   0.80, 1.15, 0.35),
]

for nome, gravidade, lentidao, reforco in OPCOES:
    print(f"\n{nome}  ->  VOZ_GRAVIDADE={gravidade}  VOZ_LENTIDADE={lentidao}  "
          f"REFORCO_GRAVES={reforco}")
    caminho = os.path.join(PASTA, "teste_tom.wav")
    voz_jarvis.gerar_wav(FRASE, MODELO, caminho, gravidade, lentidao, reforco)
    with wave.open(caminho, "rb") as w:
        duracao = w.getnframes() / w.getframerate()
    print(f"   duração: {duracao:.1f} s")
    winsound.PlaySound(caminho, winsound.SND_FILENAME)
    time.sleep(0.6)

try:
    os.remove(os.path.join(PASTA, "teste_tom.wav"))
except OSError:
    pass
print("\nPronto. Copie os números da sua preferida para o topo do voz_jarvis.py.")
