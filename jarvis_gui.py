import os, queue, subprocess, threading, time, wave
from datetime import datetime
import requests, winsound
import customtkinter as ctk
from tkinter import filedialog
from faster_whisper import WhisperModel
from acoes import tentar_acao
from info import tentar_info
from escuta import esperar_duas_palmas, gravar_ate_silencio, medir_ruido
from confirmacao import interpretar_resposta
import documentos
import criador
import lembretes
import servidor
import voz_jarvis
try:
    import botao_energia
except Exception:
    botao_energia = None

# ---------- CONFIGURAÇÕES ----------
MODELO_IA = "llama3.2:3b"
VOZ = "pt_BR-cadu-medium.onnx"
WHISPER = "base"
CONFIRMAR_POR_VOZ = True   # False = envia direto, sem perguntar (só vale para voz)
SERVIDOR_CELULAR = True    # False = não liga o servidor do celular
NUM_CTX = 4096             # memória de contexto do Llama (igual em todas as chamadas, para não recarregar o modelo)
PASTA = os.path.dirname(os.path.abspath(__file__))
# -----------------------------------

os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

AZUL = "#1f9fff"
LARGURA_BARRA = 270        # largura da barra lateral aberta (em pixels)
COR_BARRA = "#1c1c1c"
EFEITO_ENERGIA = True      # False = botões comuns, sem a borda de energia
COR_FUNDO = "#242424"      # cor de fundo da área principal (os botões se misturam com ela)
COR_ENERGIA = "#3fb8ff"    # cor da energia nos botões da barra lateral
CORES_STATUS = {
    "Carregando...": "#888888",
    "Pronto": AZUL,
    "Aguardando 2 palmas...": "#7fb2ff",
    "Prepare-se...": "#f5c542",
    "Ouvindo... fale agora": "#3ddc84",
    "Confirmando...": "#f5c542",
    "Diga sim ou não...": "#3ddc84",
    "Pensando...": "#ff9f43",
    "Lendo documento...": "#ff9f43",
    "Falando...": "#00e5ff",
    "Cancelando...": "#ff5c5c",
    "Celular: transcrevendo...": "#ff9f43",
    "Celular: pensando...": "#ff9f43",
    "Celular: falando...": "#00e5ff",
    "Escrevendo o arquivo...": "#ff9f43",
    "Erro": "#ff5c5c",
}


def prompt_sistema():
    hoje = datetime.now().strftime("%d/%m/%Y")
    return ("Você é o Jarvis, um assistente pessoal. Responda sempre em português do Brasil, "
            "de forma curta e direta, em no máximo 2 frases. "
            "Não use emojis, asteriscos nem listas. "
            f"A data de hoje é {hoje}. "
            "Se não tiver certeza de algo, diga que não sabe.")


class JarvisApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.title("Jarvis")
        self.geometry("930x760")
        self.minsize(700, 600)

        self.fila = queue.Queue()
        self.ocupado = True
        self.stt = None
        self.palmas_on = True
        self.cancelado = False
        self.doc_atual = None
        self.modo_doc = True
        self.barra_aberta = True
        self._animando = False
        self._assinatura_agenda = None
        self.trava = threading.Lock()
        self.historico = [{"role": "system", "content": prompt_sistema()}]

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self.criar_barra_lateral()
        self.criar_area_principal()
        criador.garantir_busca(documentos)          # arquivos criados também podem ser lidos e resumidos
        if EFEITO_ENERGIA and botao_energia is not None:
            botao_energia.iniciar(self)

        self.bind("<Escape>", lambda e: self.cancelar())
        self.bind("<Control-b>", lambda e: self.alternar_barra())

        self.after(100, self.processar_fila)
        self.after(500, self.ciclo_agenda)
        threading.Thread(target=self.carregar_whisper, daemon=True).start()
        threading.Thread(target=self.loop_palmas, daemon=True).start()
        threading.Thread(target=self.loop_agendador, daemon=True).start()
        if SERVIDOR_CELULAR:
            threading.Thread(target=self.iniciar_servidor, daemon=True).start()

    # ---------- Montagem da janela ----------
    def criar_botao(self, pai, fundo, energia=None, **opcoes):
        """Botão com borda de energia. Se algo falhar, devolve um botão comum."""
        if EFEITO_ENERGIA and botao_energia is not None:
            try:
                return botao_energia.BotaoEnergia(pai, fundo=fundo,
                                                  cor_energia=energia or COR_ENERGIA, **opcoes)
            except Exception as e:
                print("Borda de energia desligada neste botão:", e)
        return ctk.CTkButton(pai, **opcoes)

    def abrir_pasta_arquivos(self):
        try:
            criador.PASTA_SAIDA.mkdir(parents=True, exist_ok=True)
            os.startfile(str(criador.PASTA_SAIDA))
        except Exception as e:
            self.escrever("sistema", f"Não consegui abrir a pasta: {e}")

    def _titulo_secao(self, pai, texto):
        ctk.CTkLabel(pai, text=texto, anchor="w", text_color="#8a8a8a",
                     font=ctk.CTkFont(size=12, weight="bold")).pack(
                         fill="x", padx=16, pady=(18, 6))

    def criar_barra_lateral(self):
        """Barra à esquerda que expande e contrai (botão ☰ ou Ctrl+B)."""
        self.barra = ctk.CTkFrame(self, width=LARGURA_BARRA, corner_radius=0,
                                  fg_color=COR_BARRA)
        self.barra.grid(row=0, column=0, sticky="ns")
        # O conteúdo tem largura fixa: quando a barra encolhe, ele só é cortado
        # (em vez de ficar espremido).
        c = ctk.CTkFrame(self.barra, width=LARGURA_BARRA, corner_radius=0, fg_color=COR_BARRA)
        c.place(x=0, y=0, relheight=1)      # no customtkinter, a largura vai no construtor
        self.barra_conteudo = c
        largura_texto = LARGURA_BARRA - 40

        # --- Documento ---
        self._titulo_secao(c, "DOCUMENTO")
        self.btn_arquivo = self.criar_botao(c, COR_BARRA, text="Escolher arquivo", height=34,
                                            command=self.escolher_arquivo, state="disabled")
        self.btn_arquivo.pack(fill="x", padx=16)
        self.lbl_doc = ctk.CTkLabel(c, text="Nenhum documento carregado", anchor="w",
                                    justify="left", wraplength=largura_texto,
                                    text_color="#aaaaaa")
        self.lbl_doc.pack(fill="x", padx=16, pady=(8, 4))
        self.btn_esquecer = self.criar_botao(c, COR_BARRA, text="Esquecer documento", height=30,
                                             fg_color="#2b2b2b", hover_color="#3a3a3a",
                                             command=self.esquecer_documento)
        self.btn_esquecer.pack(fill="x", padx=16)
        self.sw_modo_doc = ctk.CTkSwitch(c, text="Responder pelo documento",
                                         command=self.alternar_modo_doc)
        self.sw_modo_doc.select()
        self.sw_modo_doc.pack(anchor="w", padx=16, pady=(10, 0))
        self.btn_pasta = self.criar_botao(c, COR_BARRA, text="Abrir pasta dos arquivos criados",
                                          height=30, fg_color="#2b2b2b", hover_color="#3a3a3a",
                                          command=self.abrir_pasta_arquivos)
        self.btn_pasta.pack(fill="x", padx=16, pady=(10, 0))

        # --- Alarmes e lembretes ---
        self._titulo_secao(c, "ALARMES E LEMBRETES")
        self.lista_agenda = ctk.CTkScrollableFrame(c, fg_color="#232323", corner_radius=8)
        self.lista_agenda.pack(fill="both", expand=True, padx=16)
        ctk.CTkLabel(c, text='Diga: "me lembre de ... daqui a 10 minutos"', anchor="w",
                     justify="left", wraplength=largura_texto, text_color="#777777",
                     font=ctk.CTkFont(size=11)).pack(fill="x", padx=16, pady=(6, 0))

        # --- Conversa ---
        self._titulo_secao(c, "CONVERSA")
        self.btn_limpar = self.criar_botao(c, COR_BARRA, text="Limpar conversa", height=32,
                                           fg_color="#2b2b2b", hover_color="#3a3a3a",
                                           command=self.limpar)
        self.btn_limpar.pack(fill="x", padx=16, pady=(0, 16))

    def criar_area_principal(self):
        p = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        p.grid(row=0, column=1, sticky="nsew")

        # --- Topo: botão da barra + estado ---
        topo = ctk.CTkFrame(p, fg_color="transparent")
        topo.pack(fill="x", padx=12, pady=(14, 0))
        self.btn_barra = self.criar_botao(topo, COR_FUNDO, "#00e5ff", text="☰", width=40, height=36,
                                          font=ctk.CTkFont(size=18), fg_color="#2b2b2b",
                                          hover_color="#3a3a3a", command=self.alternar_barra)
        self.btn_barra.pack(side="left")
        ctk.CTkFrame(topo, width=48, height=44, fg_color="transparent").pack(side="right")
        self.lbl_status = ctk.CTkLabel(topo, text="Carregando...",
                                       font=ctk.CTkFont(size=22, weight="bold"),
                                       text_color=CORES_STATUS["Carregando..."])
        self.lbl_status.pack(side="left", expand=True)

        self.sw_palmas = ctk.CTkSwitch(p, text="Ativar por 2 palmas",
                                       command=self.alternar_palmas)
        self.sw_palmas.select()
        self.sw_palmas.pack(pady=(4, 5))

        # --- Conversa ---
        self.chat = ctk.CTkTextbox(p, wrap="word", font=ctk.CTkFont(size=15),
                                   state="disabled")
        self.chat.pack(fill="both", expand=True, padx=20, pady=10)
        self.chat.tag_config("voce", foreground="#9ad1ff")
        self.chat.tag_config("jarvis", foreground="#ffffff")
        self.chat.tag_config("sistema", foreground="#ff9f9f")

        # --- Botão falar ---
        self.btn_falar = self.criar_botao(p, COR_FUNDO, "#7df9ff", text="FALAR", height=60,
                                          font=ctk.CTkFont(size=20, weight="bold"),
                                          fg_color=AZUL, hover_color="#0f7acc",
                                          command=self.clicou_falar, state="disabled")
        self.btn_falar.pack(fill="x", padx=20, pady=5)

        # --- Botão cancelar ---
        self.btn_cancelar = self.criar_botao(p, COR_FUNDO, "#ff8a5c", text="CANCELAR", height=40,
                                             font=ctk.CTkFont(size=15, weight="bold"),
                                             fg_color="#c0392b", hover_color="#962d22",
                                             command=self.cancelar, state="disabled")
        self.btn_cancelar.pack(fill="x", padx=20, pady=(0, 5))

        # --- Campo de texto ---
        linha = ctk.CTkFrame(p, fg_color="transparent")
        linha.pack(fill="x", padx=20, pady=(5, 15))
        self.entrada = ctk.CTkEntry(linha, placeholder_text="Ou digite aqui e aperte Enter...",
                                    height=40)
        self.entrada.pack(side="left", fill="x", expand=True)
        self.entrada.bind("<Return>", lambda e: self.clicou_enviar())
        self.btn_enviar = self.criar_botao(linha, COR_FUNDO, "#00e5ff", text="Enviar", width=80,
                                           height=40, command=self.clicou_enviar, state="disabled")
        self.btn_enviar.pack(side="left", padx=(8, 0))

    # ---------- Barra lateral: abrir, fechar e lista de avisos ----------
    def alternar_barra(self):
        if self._animando:
            return
        self.barra_aberta = not self.barra_aberta
        if self.barra_aberta:
            self.barra.grid()                   # volta a mostrar antes de crescer
            self.atualizar_agenda(forcar=True)
        self._animando = True
        self._passo_barra(0)

    def _passo_barra(self, i, passos=10):
        t = (i + 1) / passos
        t = 1 - (1 - t) ** 2                    # começa rápido e desacelera no fim
        de, ate = (0, LARGURA_BARRA) if self.barra_aberta else (LARGURA_BARRA, 0)
        self.barra.configure(width=max(1, int(de + (ate - de) * t)))
        if i + 1 < passos:
            self.after(15, lambda: self._passo_barra(i + 1, passos))
        else:
            if not self.barra_aberta:
                self.barra.grid_remove()
            self._animando = False

    def ciclo_agenda(self):
        if self.barra_aberta:
            self.atualizar_agenda()
        self.after(3000, self.ciclo_agenda)

    def atualizar_agenda(self, forcar=False):
        """Redesenha a lista de alarmes e lembretes, só se algo mudou."""
        try:
            itens = lembretes.listar()
        except Exception:
            itens = []
        assinatura = (datetime.now().date(),
                      tuple((i["id"], i["quando"], i["texto"], i["repetir"]) for i in itens))
        if assinatura == self._assinatura_agenda and not forcar:
            return
        self._assinatura_agenda = assinatura
        for w in self.lista_agenda.winfo_children():
            w.destroy()
        if not itens:
            ctk.CTkLabel(self.lista_agenda, text="Nada agendado.",
                         text_color="#888888").pack(pady=12)
            return
        for it in itens:
            linha = ctk.CTkFrame(self.lista_agenda, fg_color="#2b2b2b", corner_radius=6)
            linha.pack(fill="x", padx=2, pady=3)
            linha.grid_columnconfigure(0, weight=1)
            texto = it["titulo"] + ("\n" + it["detalhe"] if it["detalhe"] else "")
            ctk.CTkLabel(linha, text=texto, anchor="w", justify="left",
                         wraplength=LARGURA_BARRA - 110,
                         font=ctk.CTkFont(size=12)).grid(
                             row=0, column=0, sticky="w", padx=(8, 0), pady=6)
            ctk.CTkButton(linha, text="×", width=28, height=28,
                          font=ctk.CTkFont(size=16), fg_color="transparent",
                          hover_color="#c0392b",
                          command=lambda i=it["id"]: self.apagar_aviso(i)).grid(
                              row=0, column=1, padx=4)

    def apagar_aviso(self, id_aviso):
        lembretes.remover(id_aviso)
        self.atualizar_agenda(forcar=True)

    # ---------- Interface (sempre na thread principal) ----------
    def processar_fila(self):
        try:
            while True:
                tipo, a, b = self.fila.get_nowait()
                if tipo == "status":
                    self.lbl_status.configure(text=a, text_color=CORES_STATUS.get(a, AZUL))
                elif tipo == "chat":
                    self.escrever(a, b)
                elif tipo == "livre":
                    self.ocupado = not a
                    estado = "normal" if a else "disabled"
                    self.btn_falar.configure(state=estado)
                    self.btn_enviar.configure(state=estado)
                    self.btn_arquivo.configure(state=estado)
                    self.btn_cancelar.configure(state="disabled" if a else "normal")
                elif tipo == "doc":
                    self.mostrar_documento(a)
                elif tipo == "alarme":
                    self.tocar_alarme(a, b)
                elif tipo == "agenda":
                    self.atualizar_agenda(forcar=True)
        except queue.Empty:
            pass
        self.after(100, self.processar_fila)

    def escrever(self, quem, texto):
        nomes = {"voce": "Você", "jarvis": "Jarvis", "sistema": "Aviso"}
        self.chat.configure(state="normal")
        self.chat.insert("end", f"{nomes[quem]}: {texto}\n\n", quem)
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def limpar(self):
        self.chat.configure(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.configure(state="disabled")
        self.historico = [{"role": "system", "content": prompt_sistema()}]

    def clicou_falar(self):
        if self.ocupado:
            return
        self.cancelado = False
        self.fila.put(("livre", False, None))
        threading.Thread(target=self.fluxo_voz, daemon=True).start()

    def clicou_enviar(self):
        texto = self.entrada.get().strip()
        if self.ocupado or not texto:
            return
        self.entrada.delete(0, "end")
        self.cancelado = False
        self.fila.put(("livre", False, None))
        threading.Thread(target=self.fluxo_texto, args=(texto,), daemon=True).start()

    def mostrar_documento(self, nome):
        if nome:
            if len(nome) > 40:
                nome = nome[:37] + "..."
            self.lbl_doc.configure(text="Documento: " + nome, text_color="#9ad1ff")
        else:
            self.lbl_doc.configure(text="Nenhum documento carregado", text_color="#aaaaaa")

    def alternar_modo_doc(self):
        self.modo_doc = bool(self.sw_modo_doc.get())

    def esquecer_documento(self):
        self.doc_atual = None
        self.mostrar_documento(None)

    def escolher_arquivo(self):
        if not self.reservar():                 # trava as palmas enquanto a janela está aberta
            return
        caminho = filedialog.askopenfilename(
            parent=self, title="Escolha um documento",
            filetypes=[("Documentos", "*.pdf *.docx *.xlsx *.txt *.md *.csv *.json *.log"),
                       ("Todos os arquivos", "*.*")])
        if not caminho:
            self.liberar()
            return
        threading.Thread(target=self.carregar_arquivo, args=(caminho,), daemon=True).start()

    def carregar_arquivo(self, caminho):
        try:
            self.fila.put(("status", "Lendo documento...", None))
            doc = documentos.carregar(caminho)
            self.doc_atual = doc
            self.fila.put(("doc", doc["nome"], None))
            aviso = (" " + doc["aviso"]) if doc["aviso"] else ""
            self.fila.put(("chat", "sistema",
                           f"Documento carregado: {doc['nome']} ({len(doc['texto'])} caracteres)."
                           f"{aviso} Peça um resumo ou faça uma pergunta sobre ele."))
        except documentos.ErroDocumento as e:
            self.fila.put(("chat", "sistema", str(e)))
        except Exception as e:
            self.fila.put(("chat", "sistema", f"Erro ao ler o arquivo: {e}"))
        finally:
            self.liberar()

    def alternar_palmas(self):
        self.palmas_on = bool(self.sw_palmas.get())
        if not self.palmas_on and not self.ocupado:
            self.fila.put(("status", "Pronto", None))

    def cancelar(self):
        if self.btn_cancelar.cget("state") == "disabled":
            return
        self.cancelado = True
        self.fila.put(("status", "Cancelando...", None))

    # ---------- Trabalho pesado (thread separada) ----------
    def carregar_whisper(self):
        try:
            self.stt = WhisperModel(WHISPER, device="cpu", compute_type="int8")
            self.fila.put(("status", "Pronto", None))
            self.fila.put(("livre", True, None))
        except Exception as e:
            self.fila.put(("status", "Erro", None))
            self.fila.put(("chat", "sistema", f"Falha ao carregar o Whisper: {e}"))

    def loop_palmas(self):
        while True:
            if not self.palmas_on or self.ocupado or self.stt is None:
                time.sleep(0.3)
                continue
            self.fila.put(("status", "Aguardando 2 palmas...", None))
            ruido = esperar_duas_palmas(
                parar=lambda: self.ocupado or not self.palmas_on)
            if ruido is None:
                continue
            self.cancelado = False
            self.ocupado = True
            self.fila.put(("livre", False, None))
            winsound.Beep(1000, 100)            # confirma que ouviu as palmas
            self.fluxo_voz(ruido)
            time.sleep(0.7)                     # evita pegar o eco da própria voz

    def fluxo_voz(self, ruido=None):
        try:
            self.fila.put(("status", "Prepare-se...", None))
            if ruido is None:
                ruido = medir_ruido(0.5)        # clique no botão: mede o ambiente
            else:
                time.sleep(0.35)                # palmas: deixa o som das palmas passar
            if self.cancelado:
                self.finalizar()
                return
            self.fila.put(("status", "Ouvindo... fale agora", None))
            audio = gravar_ate_silencio(ruido, parar=lambda: self.cancelado)
            if self.cancelado:
                self.finalizar()
                return
            if audio is None:
                self.fila.put(("chat", "sistema", "Não ouvi nada, tente de novo."))
                self.finalizar()
                return
            self.fila.put(("status", "Pensando...", None))
            segs, _ = self.stt.transcribe(audio, language="pt", vad_filter=True)
            pergunta = " ".join(s.text for s in segs).strip()
            if self.cancelado:
                self.finalizar()
                return
            if not pergunta:
                self.fila.put(("chat", "sistema", "Não entendi, tente de novo."))
                self.finalizar()
                return
            self.fila.put(("chat", "voce", pergunta))
            if CONFIRMAR_POR_VOZ:
                decisao = self.confirmar_por_voz(pergunta, ruido)
                if self.cancelado:
                    self.finalizar()
                    return
                if decisao is None:
                    self.fila.put(("chat", "sistema",
                                   "Não entendi a resposta. Mensagem descartada."))
                    self.finalizar()
                    return
                if decisao is False:
                    self.fila.put(("chat", "sistema", "Mensagem descartada."))
                    self.finalizar()
                    return
            self.responder(pergunta, mostrar=False)
        except Exception as e:
            self.fila.put(("chat", "sistema", f"Erro: {e}"))
            self.finalizar()

    def confirmar_por_voz(self, pergunta, ruido):
        """Pergunta em voz alta e escuta sim ou não. True, False ou None (sem resposta clara)."""
        frase = f"Você disse: {pergunta}. Posso enviar?"
        for _ in range(2):
            self.fila.put(("status", "Confirmando...", None))
            self.falar(frase)
            if self.cancelado:
                return None
            time.sleep(0.4)                     # deixa o eco da própria voz passar
            self.fila.put(("status", "Diga sim ou não...", None))
            audio = gravar_ate_silencio(ruido, parar=lambda: self.cancelado,
                                        espera_inicio=5.0, silencio_fim=0.8, maximo=6.0)
            if self.cancelado:
                return None
            if audio is not None:
                self.fila.put(("status", "Pensando...", None))
                segs, _ = self.stt.transcribe(audio, language="pt", vad_filter=False)
                texto = " ".join(x.text for x in segs).strip()
                decisao = interpretar_resposta(texto)
                if decisao is not None:
                    return decisao
            frase = "Não entendi. Diga sim para enviar ou não para cancelar."
        return None

    def fluxo_texto(self, pergunta):
        try:
            self.responder(pergunta)
        except Exception as e:
            self.fila.put(("chat", "sistema", f"Erro: {e}"))
            self.finalizar()

    def responder(self, pergunta, mostrar=True):
        if mostrar:
            self.fila.put(("chat", "voce", pergunta))
        resposta = None
        comando = lembretes.interpretar(pergunta)     # criar, listar ou cancelar alarme/lembrete?
        if comando is not None:
            resposta = lembretes.executar(comando)
            self.fila.put(("agenda", None, None))      # atualiza a lista da barra lateral
        if resposta is None:
            resposta = self.tentar_criar_arquivo(pergunta)    # criar ou salvar um arquivo?
        doc_ativo = self.doc_atual is not None and self.modo_doc
        if resposta is None and (documentos.parece_pedido(pergunta, self.doc_atual)
                                 or (doc_ativo and not documentos.parece_assunto_do_pc(pergunta))):
            resposta = self.tentar_documento(pergunta, forcar=doc_ativo)
        if resposta is None:
            resposta = tentar_info(pergunta)      # pesquisa, hora, data ou clima?
        if resposta is None:
            resposta = tentar_acao(pergunta)      # abrir programa ou site?
        if resposta is None:                      # nenhum dos dois: vai para o Llama
            self.fila.put(("status", "Pensando...", None))
            resposta = self.pensar(pergunta)
        if self.cancelado:
            self.finalizar()
            return
        resposta = resposta or "Não tenho uma resposta para isso."
        self.fila.put(("chat", "jarvis", resposta))
        self.fila.put(("status", "Falando...", None))
        self.falar(resposta)
        self.finalizar()

    def finalizar(self):
        if self.cancelado:
            self.fila.put(("chat", "sistema", "Mensagem cancelada."))
        self.cancelado = False
        self.fila.put(("status", "Pronto", None))
        self.fila.put(("livre", True, None))

    def tentar_criar_arquivo(self, pergunta):
        """Cria arquivos a pedido. Devolve a resposta, ou None se não era esse tipo de pedido."""
        plano = criador.interpretar(pergunta, self.historico)
        if plano is None:
            return None
        if plano["acao"] == "erro":
            return plano["texto"]
        conteudo = None
        if plano["ia"]:
            self.fila.put(("status", "Escrevendo o arquivo...", None))
            self.fila.put(("chat", "sistema",
                           "Escrevendo o texto. Em CPU isso pode levar um ou dois minutos."))
            conteudo = self.escrever_com_ia(plano["ia"])
            if self.cancelado:
                return ""
            if not conteudo:
                return "Não consegui escrever o texto. Confira se o Ollama está aberto."
        try:
            caminho, aviso = criador.criar(plano, conteudo)
        except Exception as e:
            return f"Não consegui criar o arquivo: {e}"
        self.fila.put(("chat", "sistema", f"Salvo em: {caminho}"))
        resposta = f"Pronto. Criei o arquivo {caminho.stem} na pasta {caminho.parent.name}."
        if aviso:
            resposta += " " + aviso
        return resposta

    def escrever_com_ia(self, pedido):
        """Pede ao Llama o texto que vai dentro do arquivo."""
        msgs = [{"role": "system", "content":
                 "Você escreve o conteúdo de arquivos para o usuário. Responda SOMENTE com o "
                 "texto que deve ficar dentro do arquivo, em português do Brasil, sem comentários "
                 "antes ou depois, sem emojis e sem blocos de código. Seja claro e objetivo, "
                 "com no máximo 250 palavras."},
                {"role": "user", "content": pedido}]
        try:
            r = requests.post("http://localhost:11434/api/chat", json={
                "model": MODELO_IA, "messages": msgs, "stream": False, "keep_alive": "10m",
                "options": {"num_ctx": NUM_CTX, "temperature": 0.6, "num_predict": 700}},
                timeout=900).json()
            return criador.limpar_resposta_ia(r["message"]["content"])
        except Exception:
            return ""

    def tentar_documento(self, pergunta, forcar=False):
        """Analisa ou abre arquivos do PC. Devolve a resposta, ou None se não era pedido de arquivo."""
        self.fila.put(("status", "Lendo documento...", None))
        try:
            pedido = documentos.preparar(pergunta, self.doc_atual, forcar)
        except documentos.ErroDocumento as e:
            return str(e)
        if pedido is None:
            return None
        if pedido["tipo"] == "direto":
            return pedido["resposta"]
        doc = pedido["doc"]
        self.doc_atual = doc
        self.fila.put(("doc", doc["nome"], None))
        self.fila.put(("chat", "sistema", pedido["nota"]))
        self.fila.put(("status", "Pensando...", None))
        return self.pensar_documento(pergunta, pedido["mensagem"], doc["nome"])

    def pensar_documento(self, pergunta, mensagem, nome):
        """Pergunta ao Llama sobre o trecho do documento (sem misturar com o histórico)."""
        msgs = [{"role": "system", "content": documentos.PROMPT_SISTEMA},
                {"role": "user", "content": mensagem}]
        try:
            r = requests.post("http://localhost:11434/api/chat", json={
                "model": MODELO_IA, "messages": msgs, "stream": False,
                "keep_alive": "10m",
                "options": {"num_ctx": NUM_CTX, "temperature": 0.2, "num_predict": 350}},
                timeout=900).json()
            resposta = r["message"]["content"].strip()
        except Exception:
            return "Não consegui falar com o Ollama. Confira se ele está aberto."
        if self.cancelado:
            return ""
        # guarda só a pergunta e a resposta (sem o texto do arquivo) para a conversa continuar
        self.historico.append({"role": "user",
                               "content": f'(sobre o arquivo "{nome}") {pergunta}'})
        self.historico.append({"role": "assistant", "content": resposta})
        while len(self.historico) > 11:
            del self.historico[1:3]
        return resposta

    def pensar(self, texto):
        self.historico.append({"role": "user", "content": texto})
        try:
            r = requests.post("http://localhost:11434/api/chat", json={
                "model": MODELO_IA, "messages": self.historico,
                "stream": False, "keep_alive": "10m",
                "options": {"num_ctx": NUM_CTX}}, timeout=180).json()
            resposta = r["message"]["content"]
        except Exception:
            self.historico.pop()
            return "Não consegui falar com o Ollama. Confira se ele está aberto."
        if self.cancelado:                      # descarta e esquece a pergunta
            self.historico.pop()
            return ""
        self.historico.append({"role": "assistant", "content": resposta})
        if len(self.historico) > 11:
            del self.historico[1:3]
        return resposta

    def gerar_voz(self, texto, arquivo):
        """Gera o áudio com o Piper e devolve o caminho completo do .wav."""
        caminho = os.path.join(PASTA, arquivo)
        return voz_jarvis.gerar_wav(texto, os.path.join(PASTA, VOZ), caminho)

    def falar(self, texto):
        if self.cancelado:
            return
        caminho = self.gerar_voz(texto, "fala.wav")
        if self.cancelado:
            return
        with wave.open(caminho, "rb") as w:
            duracao = w.getnframes() / w.getframerate()
        winsound.PlaySound(caminho, winsound.SND_FILENAME | winsound.SND_ASYNC)
        fim = time.time() + duracao + 0.3
        while time.time() < fim and not self.cancelado:
            time.sleep(0.05)
        if self.cancelado:
            winsound.PlaySound(None, winsound.SND_PURGE)

    # ---------- Alarmes e lembretes ----------
    def loop_agendador(self):
        """Confere a agenda a cada segundo e avisa quando chega a hora."""
        while True:
            try:
                vencidos = lembretes.coletar_vencidos()
                for item, perdido in vencidos:
                    self.fila.put(("alarme", item, perdido))
                if vencidos:
                    self.fila.put(("agenda", None, None))
                time.sleep(1)
            except Exception as e:
                self.fila.put(("chat", "sistema", f"Erro na agenda de alarmes: {e}"))
                time.sleep(30)

    def tocar_alarme(self, item, perdido):
        """Chamado na thread principal quando um aviso chega na hora."""
        aviso = lembretes.texto_aviso(item)
        if perdido:
            aviso = "Perdido enquanto o Jarvis estava fechado. " + aviso
        self.escrever("sistema", aviso)
        parar = threading.Event()
        self.abrir_janela_alarme(item, aviso, parar)
        if perdido:
            winsound.MessageBeep()
        else:
            threading.Thread(target=self.som_alarme, args=(item, parar), daemon=True).start()

    def abrir_janela_alarme(self, item, aviso, parar):
        janela = ctk.CTkToplevel(self)
        janela.title("Jarvis - Aviso")
        janela.geometry("440x220")
        janela.attributes("-topmost", True)

        def parar_tudo():
            parar.set()
            janela.destroy()

        def adiar():
            lembretes.adiar(item, lembretes.SONECA_MIN)
            self.escrever("sistema", f"Adiado por {lembretes.SONECA_MIN} minutos.")
            self.atualizar_agenda(forcar=True)
            parar_tudo()

        ctk.CTkLabel(janela, text=aviso, wraplength=400,
                     font=ctk.CTkFont(size=20, weight="bold")).pack(
                         padx=20, pady=(25, 15), expand=True)
        linha = ctk.CTkFrame(janela, fg_color="transparent")
        linha.pack(pady=(0, 20))
        ctk.CTkButton(linha, text="Parar", width=150, height=40, command=parar_tudo,
                      fg_color="#c0392b", hover_color="#962d22").pack(side="left", padx=8)
        ctk.CTkButton(linha, text=f"Adiar {lembretes.SONECA_MIN} min", width=150, height=40,
                      command=adiar).pack(side="left", padx=8)
        janela.protocol("WM_DELETE_WINDOW", parar_tudo)
        janela.bind("<Escape>", lambda e: parar_tudo())
        janela.lift()
        janela.after(300, janela.focus_force)

    def som_alarme(self, item, parar):
        """Apita, fala o aviso quando o Jarvis estiver livre e, se for alarme, continua
        apitando até você apertar Parar (no máximo uns 2 minutos)."""
        def bipes():
            for _ in range(3):
                if parar.is_set():
                    return
                winsound.Beep(1000, 250)
                time.sleep(0.1)

        bipes()
        limite = time.time() + 30
        while not parar.is_set() and time.time() < limite:
            if self.reservar():
                try:
                    self.fila.put(("status", "Falando...", None))
                    self.falar(lembretes.frase_falada(item))
                except Exception as e:
                    self.fila.put(("chat", "sistema", f"Não consegui falar o aviso: {e}"))
                finally:
                    self.liberar()
                break
            time.sleep(0.5)
        if item["tipo"] == "alarme":
            for _ in range(40):
                if parar.wait(3.0):
                    return
                bipes()

    # ---------- Celular (chamado pelo servidor.py) ----------
    def iniciar_servidor(self):
        try:
            r = servidor.iniciar(self)
        except Exception as e:
            self.fila.put(("chat", "sistema", f"Servidor do celular não iniciou: {e}"))
            return
        for erro in r["erros"]:
            self.fila.put(("chat", "sistema", f"Servidor do celular: não consegui abrir {erro}"))
        if r["ip"] and r["ip"] in r["ativos"]:
            self.fila.put(("chat", "sistema",
                           f"Celular: abra http://{r['ip']}:{r['porta']} e use o token {r['token']}"))
        elif r["ativos"]:
            self.fila.put(("chat", "sistema",
                           "Servidor do celular ligado só neste PC (Tailscale não encontrado)."))

    def reservar(self):
        """Marca o Jarvis como ocupado para um pedido do celular. False se já estiver em uso."""
        with self.trava:
            if self.ocupado:
                return False
            self.ocupado = True
        self.cancelado = False
        self.fila.put(("livre", False, None))
        return True

    def liberar(self):
        self.cancelado = False
        self.fila.put(("status", "Pronto", None))
        self.fila.put(("livre", True, None))

    def remoto_transcrever(self, caminho, vad=True):
        if self.stt is None:
            return "carregando", None
        if not self.reservar():
            return "ocupado", None
        try:
            self.fila.put(("status", "Celular: transcrevendo...", None))
            segs, _ = self.stt.transcribe(caminho, language="pt", vad_filter=vad)
            texto = " ".join(s.text for s in segs).strip()
            return "ok", texto
        finally:
            self.liberar()

    def remoto_falar(self, texto):
        """Só gera a voz de uma frase para o celular (ex.: 'Você disse ... Posso enviar?')."""
        if not self.reservar():
            return "ocupado", None, None
        try:
            self.fila.put(("status", "Celular: falando...", None))
            caminho = self.gerar_voz(texto, "fala_celular.wav")
            with open(caminho, "rb") as f:
                audio = f.read()
            return "ok", texto, audio
        except Exception as e:
            self.fila.put(("chat", "sistema", f"Erro ao gerar a voz do celular: {e}"))
            return "erro", str(e), None
        finally:
            self.liberar()

    def remoto_perguntar(self, texto):
        if not self.reservar():
            return "ocupado", None, None, None
        try:
            self.fila.put(("chat", "voce", f"[celular] {texto}"))
            self.fila.put(("status", "Celular: pensando...", None))
            resposta = None
            caminho_download = None
            if documentos.parece_pedido(texto):
                resposta = "Por segurança, a análise de arquivos só funciona no PC."
            elif lembretes.parece_pedido(texto):
                resposta = "Alarmes e lembretes só funcionam pelo PC."
            else:
                plano = criador.interpretar(texto, self.historico)
                if plano is not None:
                    if plano.get("acao") == "erro":
                        resposta = plano["texto"]
                    elif plano.get("formato") != "py":
                        resposta = "Pelo celular, por enquanto eu consigo criar arquivos Python (.py)."
                    else:
                        self.fila.put(("status", "Escrevendo o arquivo...", None))
                        conteudo = self.escrever_codigo_com_ia(plano["ia"] or texto)
                        if not conteudo:
                            resposta = "Não consegui gerar o código. Confira se o Ollama está aberto."
                        elif self.cancelado:
                            self.fila.put(("chat", "sistema", "Pedido do celular cancelado."))
                            return "cancelado", None, None, None
                        else:
                            caminho_download, aviso = criador.criar(plano, conteudo)
                            resposta = f"Criei o arquivo {caminho_download.name}. Quer baixar para o celular?"
                            if aviso:
                                resposta += " " + aviso
                elif criador.parece_pedido(texto):
                    resposta = "Pelo celular, por enquanto eu consigo criar arquivos Python (.py)."
            if resposta is None:
                resposta = tentar_info(texto)
            if resposta is None:
                resposta = tentar_acao(texto)
            if resposta is None:
                resposta = self.pensar(texto)
            if self.cancelado:
                self.fila.put(("chat", "sistema", "Pedido do celular cancelado."))
                return "cancelado", None, None, None
            resposta = resposta or "Não tenho uma resposta para isso."
            self.fila.put(("chat", "jarvis", resposta))
            caminho = self.gerar_voz(resposta, "fala_celular.wav")
            with open(caminho, "rb") as f:
                audio = f.read()
            return "ok", resposta, audio, caminho_download
        except Exception as e:
            self.fila.put(("chat", "sistema", f"Erro no pedido do celular: {e}"))
            return "erro", str(e), None, None
        finally:
            self.liberar()

    def escrever_codigo_com_ia(self, pedido):
        """Gera código Python como texto; nunca o executa."""
        msgs = [{"role": "system", "content":
                 "Você é um gerador de arquivos Python 3.11. Responda SOMENTE com o código Python "
                 "completo, sem introdução, comentários fora do código ou cercas markdown. "
                 "Use nomes e mensagens em português do Brasil. Inclua validações simples e trate "
                 "erros previsíveis. Não tente executar comandos do sistema nem baixar conteúdo."},
                {"role": "user", "content": pedido}]
        try:
            r = requests.post("http://localhost:11434/api/chat", json={
                "model": MODELO_IA, "messages": msgs, "stream": False, "keep_alive": "10m",
                "options": {"num_ctx": NUM_CTX, "temperature": 0.2, "num_predict": 1800}},
                timeout=900).json()
            return criador.limpar_resposta_ia(r["message"]["content"])
        except Exception:
            return ""

if __name__ == "__main__":
    JarvisApp().mainloop()
