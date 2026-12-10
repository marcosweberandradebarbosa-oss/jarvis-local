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
Ao abrir, o JARVIS inicia o servidor do Ollama se necessário e carrega `llama3.2:3b`.
Se ainda não tiver baixado esse modelo, conecte à internet uma vez e execute
`ollama pull llama3.2:3b` no terminal. Depois o modelo pode ser usado offline.

O criador também gera `.py`, `.html` e `.css`. Para compilar `.jar` executáveis,
instale um JDK com `javac`; sem ele, o JARVIS salva o código-fonte `.java`.

## Ativação por voz
Na primeira instalação, execute `python -m pip install -r requirements.txt` e
`python baixar_modelo_ativacao.py` com a internet ligada. Depois, o reconhecimento
da frase funciona localmente e sem internet. Diga "Ei, Jarvis"; se o modelo não
reconhecer por causa do microfone ou sotaque, use as duas palmas ou o botão FALAR.
O modelo de ativação disponível reconhece a frase inglesa "Hey Jarvis", que tem
som parecido com "Ei, Jarvis".

Para atualizar o executável depois da instalação dos modelos, execute
`pyinstaller --noconfirm --clean Jarvis.spec`.

## Limitações
Modelos pequenos inventam fatos. Não use para informações críticas.

## Como usar
que horas são, pesquisa "assunto que vc quer pesquisar" no google, abre a calculadora, abre youtube
