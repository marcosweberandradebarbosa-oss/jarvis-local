import sounddevice as sd
from faster_whisper import WhisperModel

FS = 16000
SEGUNDOS = 6

print("Carregando Whisper (na primeira vez baixa o modelo, precisa de internet)...")
stt = WhisperModel("base", device="cpu", compute_type="int8")

while True:
    comando = input("\n[ENTER para gravar, ou digite 'sair'] ")
    if comando.strip().lower() == "sair":
        break
    print("Fale agora...")
    audio = sd.rec(int(SEGUNDOS * FS), samplerate=FS, channels=1, dtype="float32")
    sd.wait()
    print("Transcrevendo...")
    segs, _ = stt.transcribe(audio.flatten(), language="pt", vad_filter=True)
    texto = " ".join(s.text for s in segs).strip()
    print("Ouvi:", texto if texto else "(nada)")