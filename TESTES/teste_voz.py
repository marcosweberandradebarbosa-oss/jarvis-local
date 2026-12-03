import subprocess
frase = "Oi, eu sou o Jarvis. Você está lindo hoje. Como posso ajudar?"
for v in ["faber-medium", "cadu-medium", "jeff-medium", "edresson-low"]:
    subprocess.run(["python", "-m", "piper", "--model", f"pt_BR-{v}.onnx",
                    "--output_file", f"t_{v}.wav"],
                   input=frase.encode("utf-8"), check=True)
    print("ok:", v)