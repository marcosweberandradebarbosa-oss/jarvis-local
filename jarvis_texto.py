import subprocess, requests, winsound, os

historico = [{"role": "system", "content":
    "Você é o Jarvis, um assistente pessoal. Responda sempre em português do Brasil, "
    "de forma curta e direta, em no máximo 2 frases. "
    "Se não tiver certeza de algo, diga que não sabe e me de uma sugestão do que pesquisar no google para responder a dúvida."}]

def pensar(texto):
    historico.append({"role": "user", "content": texto})
    r = requests.post("http://localhost:11434/api/chat", json={
        "model": "llama3.2:3b", "messages": historico, "stream": False}).json()
    resposta = r["message"]["content"]
    historico.append({"role": "assistant", "content": resposta})
    return resposta

def falar(texto):
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    subprocess.run(["python", "-m", "piper", "--model", "pt_BR-cadu-medium.onnx",
                    "--output_file", "fala.wav"],
                   input=texto.encode("utf-8"), env=env, check=True)
    winsound.PlaySound("fala.wav", winsound.SND_FILENAME)

print("Jarvis pronto. Digite 'sair' para encerrar.")
while True:
    pergunta = input("\nVocê: ")
    if pergunta.strip().lower() == "sair":
        break
    resposta = pensar(pergunta)
    print("Jarvis:", resposta)
    falar(resposta)