import subprocess, os

MODELO = "jarvis-medium.onnx"
env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}

frases = {
    "t_jarvis_en.wav": "Good evening, sir. All systems are online. How may I assist you?",
    "t_jarvis_pt.wav": "Bom dia, estou aqui para ajudar você.",
}
for arquivo, frase in frases.items():
    subprocess.run(["python", "-m", "piper", "--model", MODELO,
                    "--output_file", arquivo],
                   input=frase.encode("utf-8"), env=env, check=True)
    print("ok:", arquivo)