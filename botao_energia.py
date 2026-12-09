"""Botão do customtkinter com uma borda de 'energia' que corre em volta dele.

Uso (no lugar de ctk.CTkButton):
    btn = BotaoEnergia(pai, fundo="#242424", cor_energia="#00e5ff",
                       text="FALAR", command=minha_funcao, height=60)
    btn.pack(fill="x")
    ...
    iniciar(janela)          # liga a animação (uma vez, depois de criar os botões)

O botão aceita os mesmos parâmetros do CTkButton. configure(state="disabled")
apaga a energia; configure(state="normal") acende de novo.
'fundo' é a cor do lugar onde o botão está (a borda se mistura com ela).
"""
import math
import time

try:
    import tkinter as tk
    import customtkinter as ctk
except ImportError:             # permite testar a geometria sem interface gráfica
    tk = ctk = None

INTERVALO_MS = 40               # ~25 quadros por segundo


# ---------- Cores ----------
def _rgb(cor):
    cor = cor.lstrip("#")
    return int(cor[0:2], 16), int(cor[2:4], 16), int(cor[4:6], 16)


def mistura(a, b, f):
    """Mistura duas cores '#rrggbb'. f=0 devolve a, f=1 devolve b."""
    f = max(0.0, min(1.0, f))
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    return "#%02x%02x%02x" % (round(ra + (rb - ra) * f), round(ga + (gb - ga) * f),
                              round(ba + (bb - ba) * f))


# ---------- Geometria ----------
class Contorno:
    """Contorno de um retângulo de cantos arredondados, percorrido por distância (px),
    no sentido horário, começando logo depois do canto superior esquerdo."""

    def __init__(self, x0, y0, x1, y1, raio):
        larg = max(1.0, x1 - x0)
        alt = max(1.0, y1 - y0)
        r = max(0.0, min(raio, larg / 2.0, alt / 2.0))
        w = larg - 2 * r
        h = alt - 2 * r
        arco = math.pi * r / 2.0
        self.r = r
        self.trechos = [
            (w, "reta", (x0 + r, y0, 1, 0)),
            (arco, "arco", (x1 - r, y0 + r, -90)),
            (h, "reta", (x1, y0 + r, 0, 1)),
            (arco, "arco", (x1 - r, y1 - r, 0)),
            (w, "reta", (x1 - r, y1, -1, 0)),
            (arco, "arco", (x0 + r, y1 - r, 90)),
            (h, "reta", (x0, y1 - r, 0, -1)),
            (arco, "arco", (x0 + r, y0 + r, 180)),
        ]
        self.perimetro = sum(t[0] for t in self.trechos)

    def ponto(self, s):
        if self.perimetro <= 0:
            return self.trechos[0][2][0], self.trechos[0][2][1]
        s = s % self.perimetro
        for comp, tipo, d in self.trechos:
            if s <= comp:
                if tipo == "reta":
                    return d[0] + d[2] * s, d[1] + d[3] * s
                ang = math.radians(d[2] + (90.0 * s / comp if comp > 0 else 0.0))
                return d[0] + self.r * math.cos(ang), d[1] + self.r * math.sin(ang)
            s -= comp
        d = self.trechos[-1][2]
        return d[0] + self.r * math.cos(math.radians(d[2] + 90)), d[1] + self.r * math.sin(math.radians(d[2] + 90))

    def pontos(self, passo=3.0):
        """Lista plana [x0, y0, x1, y1, ...] do contorno fechado, para desenhar o anel."""
        n = max(8, int(self.perimetro / passo))
        saida = []
        for i in range(n + 1):
            x, y = self.ponto(self.perimetro * i / n)
            saida += [x, y]
        return saida


def cores_do_cometa(cor, anel, n=14):
    """Da cabeça (clara) até a cauda (cor do anel): n cores."""
    cores = []
    for i in range(n):
        if i == 0:
            cores.append(mistura(cor, "#ffffff", 0.5))
        else:
            cores.append(mistura(cor, anel, (i / (n - 1.0)) ** 1.3))
    return cores


def parametros_animacao(perimetro):
    """(comprimento do cometa, nº de cometas, velocidade em px/s)."""
    comprimento = min(170.0, perimetro * 0.32)
    cometas = 2 if perimetro > 420 else 1
    volta = max(1.8, min(4.5, perimetro / 320.0))       # segundos por volta
    return comprimento, cometas, perimetro / volta


# ---------- O botão ----------
_BASE = tk.Canvas if tk else object
_CHAVES_CANVAS = ("bg", "background", "width", "height", "cursor", "highlightthickness", "bd")
_CHAVES_BOTAO = ("state", "text", "command", "fg_color", "hover_color", "font", "text_color")


class BotaoEnergia(_BASE):
    ativos = []
    _rodando = False
    SEGMENTOS = 14

    def __init__(self, master, fundo, cor_energia="#00e5ff", **opcoes):
        tk.Canvas.__init__(self, master, bg=fundo, highlightthickness=0, bd=0)
        try:
            self._fundo = fundo
            self._cor = cor_energia
            esc = self._escala()
            self._folga = max(3, int(round(4 * esc)))
            opcoes.setdefault("corner_radius", 8)
            self._raio_px = opcoes["corner_radius"] * esc
            larg = int(opcoes.get("width", 140) * esc)
            alt = int(opcoes.get("height", 28) * esc)
            tk.Canvas.configure(self, width=larg + 2 * self._folga, height=alt + 2 * self._folga)
            self._ativo = opcoes.get("state", "normal") != "disabled"
            self._contorno = None
            self._itens = []
            self._anel = None
            self._tam = (0, 0)
            self.botao = ctk.CTkButton(self, **opcoes)
            self._janela = self.create_window(self._folga, self._folga, anchor="nw",
                                              window=self.botao)
            self.bind("<Configure>", self._ao_redimensionar)
            BotaoEnergia.ativos.append(self)
        except Exception:
            try:
                tk.Canvas.destroy(self)
            except Exception:
                pass
            raise

    # --- tamanho da tela (125%, 150%...) ---
    def _escala(self):
        try:
            return max(1.0, self.winfo_fpixels("1i") / 96.0)
        except Exception:
            return 1.0

    # --- delega o resto para o CTkButton ---
    def configure(self, **kw):
        canvas = {k: kw.pop(k) for k in list(kw) if k in _CHAVES_CANVAS}
        if canvas:
            tk.Canvas.configure(self, **canvas)
        if "state" in kw:
            self._ativo = kw["state"] != "disabled"
            self._aplicar_estado()
        if kw:
            self.botao.configure(**kw)

    config = configure

    def cget(self, chave):
        if chave in _CHAVES_BOTAO and hasattr(self, "botao"):
            return self.botao.cget(chave)
        try:
            return tk.Canvas.cget(self, chave)
        except tk.TclError:
            return self.botao.cget(chave)

    def destroy(self):
        if self in BotaoEnergia.ativos:
            BotaoEnergia.ativos.remove(self)
        tk.Canvas.destroy(self)

    # --- desenho ---
    def _ao_redimensionar(self, ev):
        if (ev.width, ev.height) == self._tam:
            return
        self._tam = (ev.width, ev.height)
        self._montar()

    def _montar(self):
        w, h = self._tam
        f = self._folga
        if w < 2 * f + 10 or h < 2 * f + 10:
            return
        self.itemconfigure(self._janela, width=w - 2 * f, height=h - 2 * f)
        self.coords(self._janela, f, f)
        self.delete("energia")
        self._contorno = Contorno(f / 2.0, f / 2.0, w - f / 2.0, h - f / 2.0,
                                  self._raio_px + f / 2.0)
        self._anel_cor = mistura(self._fundo, self._cor, 0.22)
        self._anel = self.create_line(*self._contorno.pontos(3.0), fill=self._anel_cor,
                                      width=2, tags="energia")
        comprimento, cometas, self._velocidade = parametros_animacao(self._contorno.perimetro)
        self._n_cometas = cometas
        self._seg = comprimento / self.SEGMENTOS
        cores = cores_do_cometa(self._cor, self._anel_cor, self.SEGMENTOS)
        self._itens = []
        for _ in range(cometas):
            self._itens.append([
                self.create_line(0, 0, 0, 0, fill=c, width=3, capstyle="round",
                                 tags=("energia", "cometa"))
                for c in cores])
        self._aplicar_estado()

    def _aplicar_estado(self):
        if self._anel is None:
            return
        self.itemconfigure("cometa", state="normal" if self._ativo else "hidden")
        self.itemconfigure(self._anel, fill=self._anel_cor if self._ativo
                           else mistura(self._fundo, self._cor, 0.08))

    def quadro(self, agora):
        """Move a energia para a posição do instante 'agora' (segundos)."""
        if not self._ativo or self._contorno is None:
            return
        per = self._contorno.perimetro
        pos = (agora * self._velocidade) % per
        for k, itens in enumerate(self._itens):
            base = (pos + k * per / self._n_cometas) % per
            for i, item in enumerate(itens):
                x0, y0 = self._contorno.ponto(base - i * self._seg)
                x1, y1 = self._contorno.ponto(base - (i + 1) * self._seg)
                self.coords(item, x0, y0, x1, y1)

    def desligar_efeito(self):
        """Em caso de erro, o botão continua funcionando, só sem a animação."""
        if self in BotaoEnergia.ativos:
            BotaoEnergia.ativos.remove(self)
        try:
            self.itemconfigure("cometa", state="hidden")
        except Exception:
            pass


def iniciar(raiz, intervalo_ms=INTERVALO_MS):
    """Liga a animação de todos os BotaoEnergia. Chamar uma vez."""
    if BotaoEnergia._rodando:
        return
    BotaoEnergia._rodando = True

    def passo():
        agora = time.perf_counter()
        for b in list(BotaoEnergia.ativos):
            try:
                if b.winfo_exists() and b.winfo_viewable():     # janela minimizada ou barra fechada: não gasta CPU
                    b.quadro(agora)
            except Exception:
                b.desligar_efeito()
        raiz.after(intervalo_ms, passo)

    raiz.after(intervalo_ms, passo)
