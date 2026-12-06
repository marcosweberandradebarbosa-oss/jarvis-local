# Jarvis Local

Assistente de voz 100% offline e gratuito para PC, sem placa de vídeo.
Você fala, ele transcreve, pensa e responde em voz.

Fluxo: Microfone -> Whisper -> Ollama -> Piper

## Requisitos
- Windows 10/11, Python 3.11, Ollama
- 8 GB de RAM

## Instalação
1. Instale o Python 3.11 marcando "Add python.exe to PATH".
2. Instale o Ollama e rode: ollama pull llama3.2:3b
3. Rode: pip install -r requirements.txt
4. Baixe a voz: python -m piper.download_voices pt_BR-cadu-medium

## Uso
python jarvis_gui.py

Aperte ENTER, espere meio segundo e fale. Digite "sair" para encerrar.

## Limitações
Modelos pequenos inventam fatos. Não use para informações críticas.

## Como usar
que horas são, pesquisa "assunto que vc quer pesquisar" no google, abre a calculadora, abre youtube
