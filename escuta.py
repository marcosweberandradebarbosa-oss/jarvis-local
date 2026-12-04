import time
import numpy as np
import sounddevice as sd

# ---------- AJUSTES (mexa aqui se precisar calibrar) ----------
FS = 16000
BLOCO = 512                 # ~32 ms por leitura
NIVEL_MIN_PALMA = 0.08      # volume mínimo para contar como palma
SENSIBILIDADE = 6.0         # a palma precisa ser X vezes mais alta que o ruído
JANELA_MAX = 0.9            # tempo máximo entre as duas palmas (s)
JANELA_MIN = 0.12           # tempo mínimo (evita contar o eco da mesma palma)

LIMIAR_FALA_X = 3.0         # fala = X vezes o ruído de fundo
LIMIAR_FALA_MIN = 0.012     # e nunca abaixo disso
SILENCIO_FIM = 1.0          # segundos de silêncio para encerrar a fala
ESPERA_INICIO = 6.0         # tempo para você começar a falar
MAXIMO = 20.0               # duração máxima da gravação
# ---------------------------------------------------------------


def rms(x):
    return float(np.sqrt(np.mean(np.square(x)))) + 1e-9


def medir_ruido(seg=0.5):
    """Mede o ruído de fundo (usa o 20º percentil, que ignora picos de voz)."""
    niveis = []
    with sd.InputStream(samplerate=FS, channels=1, blocksize=BLOCO, dtype="float32") as s:
        for _ in range(int(seg * FS / BLOCO)):
            d, _ = s.read(BLOCO)
            niveis.append(rms(d[:, 0]))
    return float(np.percentile(niveis, 20))


def esperar_duas_palmas(parar=lambda: False, debug=False):
    """Fica escutando até ouvir duas palmas. Devolve o ruído de fundo medido,
    ou None se foi interrompido por parar()."""
    ruido = 0.005
    anterior = 0.0
    t_primeira = None
    t_ultima = 0.0
    with sd.InputStream(samplerate=FS, channels=1, blocksize=BLOCO, dtype="float32") as s:
        while not parar():
            d, _ = s.read(BLOCO)
            x = d[:, 0]
            nivel = rms(x)
            agora = time.time()
            limiar = max(ruido * SENSIBILIDADE, NIVEL_MIN_PALMA)

            if debug and nivel > 0.03:
                print(f"  nivel={nivel:.3f}  (palma precisa passar de {limiar:.3f})")

            # palma = subida brusca de volume
            subida = nivel > limiar and anterior < limiar * 0.5
            if subida and agora - t_ultima > JANELA_MIN:
                t_ultima = agora
                if t_primeira and JANELA_MIN < agora - t_primeira < JANELA_MAX:
                    return ruido
                t_primeira = agora
            elif t_primeira and agora - t_primeira > JANELA_MAX:
                t_primeira = None

            if nivel < limiar:                       # só aprende o ruído quando está calmo
                ruido = 0.98 * ruido + 0.02 * nivel
            anterior = nivel
    return None


def gravar_ate_silencio(ruido, parar=lambda: False, espera_inicio=None,
                        silencio_fim=None, maximo=None):
    """Grava até você parar de falar. Devolve o áudio (numpy) ou None se ninguém falou
    ou se foi cancelado por parar(). Os três últimos parâmetros ajustam os tempos."""
    espera_inicio = ESPERA_INICIO if espera_inicio is None else espera_inicio
    silencio_fim = SILENCIO_FIM if silencio_fim is None else silencio_fim
    maximo = MAXIMO if maximo is None else maximo
    limiar = max(ruido * LIMIAR_FALA_X, LIMIAR_FALA_MIN)
    blocos = []
    falando = False
    consecutivos = 0
    t_voz = 0.0
    t0 = time.time()
    with sd.InputStream(samplerate=FS, channels=1, blocksize=BLOCO, dtype="float32") as s:
        while True:
            if parar():
                return None
            d, _ = s.read(BLOCO)
            x = d[:, 0].copy()
            blocos.append(x)
            agora = time.time()
            if rms(x) > limiar:
                consecutivos += 1
                t_voz = agora
                if consecutivos >= 2:                # 2 blocos seguidos = começou a falar
                    falando = True
            else:
                consecutivos = 0
            if not falando and agora - t0 > espera_inicio:
                return None
            if falando and agora - t_voz > silencio_fim:
                break
            if agora - t0 > maximo:
                break
    return np.concatenate(blocos) if falando else None
