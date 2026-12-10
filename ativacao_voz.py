"""Detector local da frase de ativação Hey Jarvis (modelo openWakeWord)."""
import os
import sys


PASTA_BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
PASTA_MODELO = os.path.join(PASTA_BASE, "modelos", "hey_jarvis")


class DetectorHeyJarvis:
    def __init__(self):
        try:
            from openwakeword.model import Model
        except ImportError as e:
            raise RuntimeError(
                "A dependência openwakeword não está instalada. "
                "Execute: python -m pip install -r requirements.txt"
            ) from e

        modelo = os.path.join(PASTA_MODELO, "hey_jarvis_v0.1.onnx")
        espectrograma = os.path.join(PASTA_MODELO, "melspectrogram.onnx")
        embedding = os.path.join(PASTA_MODELO, "embedding_model.onnx")
        faltando = [p for p in (modelo, espectrograma, embedding) if not os.path.isfile(p)]
        if faltando:
            raise FileNotFoundError(
                "Arquivos do modelo Hey Jarvis ausentes. Na pasta do projeto, execute "
                "python baixar_modelo_ativacao.py."
            )

        self.modelo = Model(
            wakeword_models=[modelo],
            inference_framework="onnx",
            melspec_model_path=espectrograma,
            embedding_model_path=embedding,
            ncpu=1,
        )

    def pontuar(self, audio_pcm):
        resultados = self.modelo.predict(audio_pcm)
        return max((float(v) for v in resultados.values()), default=0.0)

    def resetar(self):
        self.modelo.reset()
