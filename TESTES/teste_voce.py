import subprocess
variantes = {
    "a_voce": "Oi, eu sou o Jarvis. Você está lindo hoje.",
    "b_vose": "Oi, eu sou o Jarvis. Vosê está lindo hoje.",
    "c_voce_sem_acento": "Oi, eu sou o Jarvis. Voce está lindo hoje.",
    "d_voceh": "Oi, eu sou o Jarvis. Vocêh está lindo hoje.",
    "e_vocea": "Oi, eu sou o Jarvis. Voçê está lindo hoje.",
}
for nome, frase in variantes.items():
    subprocess.run(["python", "-m", "piper", "--model", "pt_BR-cadu-medium.onnx",
                    "--output_file", f"v_{nome}.wav"],
                   input=frase.encode("utf-8"), check=True)
    print("ok:", nome)