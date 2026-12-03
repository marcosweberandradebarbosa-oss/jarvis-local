import subprocess, os

env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
frase = "Oi, eu sou o Jarvis. Você está lindo hoje. Não é ótimo? Até amanhã!"

subprocess.run(["python", "-m", "piper", "--model", "pt_BR-cadu-medium.onnx",
                "--output_file", "t_utf8.wav"],
               input=frase.encode("utf-8"), env=env, check=True)
print("ok")