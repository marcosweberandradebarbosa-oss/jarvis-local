import os, subprocess, requests, winsound
from datetime import datetime
import sounddevice as sd
from faster_whisper import WhisperModel

# ---------- CONFIGURAÇÕES ----------
MODELO_IA = "llama3.2:3b"
VOZ = "pt_BR-cadu-medium.onnx"      # troque pela voz que preferir
WHISPER = "base"                    # "small" é mais preciso, mas usa mais RAM
SEGUNDOS = 6                        # tempo de gravação
FS = 16000
# -----------------------------------

os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

print("Carregando Whisper...")
stt = WhisperModel(WHISPER, device="cpu", compute_type="int8")

def prompt_sistema():
    hoje = datetime.now().strftime("%d/%m/%Y")
    return ("Você é o Jarvis, um assistente pessoal. Responda sempre em português do Brasil, "
            "de forma curta e direta, em no máximo 2 frases. "
            "Não use emojis, asteriscos nem listas. "
            f"A data de hoje é {hoje}. "
            "Se não tiver certeza de algo, diga que não sabe.")

historico = [{"role": "system", "content": prompt_sistema()}]

def ouvir():
    print("Fale agora...")
    audio = sd.rec(int(SEGUNDOS * FS), samplerate=FS, channels=1, dtype="float32")
    sd.wait()
    segs, _ = stt.transcribe(audio.flatten(), language="pt", vad_filter=True)
    return " ".join(s.text for s in segs).strip()

def pensar(texto):
    historico.append({"role": "user", "content": texto})
    r = requests.post("http://localhost:11434/api/chat", json={
        "model": MODELO_IA, "messages": historico, "stream": False,
        "keep_alive": "10m"}).json()
    resposta = r["message"]["content"]
    historico.append({"role": "assistant", "content": resposta})
    if len(historico) > 11:              # evita estourar memória
        del historico[1:3]
    return resposta

def falar(texto):
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    subprocess.run(["python", "-m", "piper", "--model", VOZ,
                    "--output_file", "fala.wav"],
                   input=texto.encode("utf-8"), env=env, check=True)
    winsound.PlaySound("fala.wav", winsound.SND_FILENAME)

print("\nJarvis pronto! Aperte ENTER, espere meio segundo e fale. Digite 'sair' para encerrar.")
while True:
    comando = input("\n[ENTER para falar] ")
    if comando.strip().lower() == "sair":
        break
    pergunta = ouvir()
    if not pergunta:
        print("Não ouvi nada, tente de novo.")
        continue
    print("Você:", pergunta)
    resposta = pensar(pergunta)
    print("Jarvis:", resposta)
    falar(resposta)