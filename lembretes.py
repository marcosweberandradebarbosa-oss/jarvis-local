"""Alarmes e lembretes do Jarvis (tudo offline).

Entende frases como:
    "me acorde às 7 horas"                       "alarme para as 6 e meia"
    "me lembre de tomar remédio daqui a 30 minutos"
    "me lembre amanhã às 9 da manhã de ligar para o João"
    "todo dia às 7 da manhã me lembre de tomar vitamina"
    "me acorde de segunda a sexta às 6 e 45"     "timer de 10 minutos"
    "quais alarmes eu tenho"                     "cancele o alarme das 7"
    "cancele todos os lembretes"

Os avisos ficam em lembretes.json (mesma pasta). Para testar frases sem abrir
a janela, rode:  python lembretes.py
"""
import json
import os
import re
import threading
import unicodedata
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path

# ---------- AJUSTES ----------
ARQUIVO = Path(__file__).resolve().parent / "lembretes.json"
TOLERANCIA_MIN = 10     # aviso que passou há mais que isso (Jarvis fechado) vira "perdido"
SONECA_MIN = 5          # botão "Adiar"
# -----------------------------

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
        "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]
MESES_NUM = {"janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5,
             "junho": 6, "julho": 7, "agosto": 8, "setembro": 9,
             "outubro": 10, "novembro": 11, "dezembro": 12}
DIAS_NUM = {"segunda": 0, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4,
            "sabado": 5, "domingo": 6}

TEXTO_ACORDAR = "Hora de acordar"
TEXTO_TIMER = "O timer terminou"
TEXTOS_PADRAO = (TEXTO_ACORDAR, TEXTO_TIMER)

UNIDADES = {"zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3,
            "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8,
            "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13,
            "catorze": 14, "quatorze": 14, "quinze": 15, "dezesseis": 16,
            "dezessete": 17, "dezoito": 18, "dezenove": 19}
DEZENAS = {"vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50,
           "sessenta": 60, "setenta": 70, "oitenta": 80, "noventa": 90}
UNIDADES_TEMPO = {"hora", "horas", "minuto", "minutos", "segundo", "segundos",
                  "dia", "dias"}

# Palavras de comando que saem do texto do lembrete.
CMD = {"lembre", "lembra", "lembrete", "lembretes", "lembre-me", "avise",
       "avisa", "avise-me", "chame", "chama", "chame-me", "alarme", "alarmes",
       "despertador", "timer", "temporizador", "cronometro", "acorde",
       "acorda", "acordar", "acorde-me", "marque", "marcar", "coloque",
       "colocar", "programe", "programar", "defina", "definir", "crie",
       "criar", "agende", "agendar", "configure", "configurar", "ponha",
       "bote", "adicione", "adicionar", "anote", "faca", "fazer"}
VERBOS_CMD = {"lembre", "lembra", "avise", "avisa", "chame", "chama",
              "acorde", "acorda", "acordar"}
SUBSTANTIVOS_CMD = {"alarme", "alarmes", "lembrete", "lembretes",
                    "despertador", "timer", "temporizador", "cronometro"}
ARTIGOS = {"um", "uma", "o", "a", "meu", "minha"}
LIDERES = {"jarvis", "por", "favor", "pode", "poderia", "voce", "quero",
           "preciso", "gostaria", "me", "um", "uma", "o", "a", "de", "que",
           "para", "pra", "as", "as_", "a_", "ao", "em", "e", "ate", "da",
           "do", "das", "dos"}
FINAIS = {"de", "que", "para", "pra", "a", "o", "as", "as_", "a_", "ao", "e",
          "em", "no", "na", "do", "da", "por", "favor"}
STOP_CANCELAR = {"meu", "minha", "meus", "minhas", "esse", "essa", "este",
                 "esta", "aquele", "aquela", "ultimo", "ultima", "proximo",
                 "proxima", "ai", "tambem", "agora", "por", "favor", "jarvis",
                 "pode", "poderia", "que", "de", "da", "do", "das", "dos",
                 "para", "pra", "e", "o", "a", "os", "as", "um", "uma",
                 "todos", "todas", "isso", "as_", "a_", "ao"}


class _Erro(Exception):
    """Mensagem pronta para falar."""


# ---------- Texto em palavras ----------
RE_PALAVRA = re.compile(
    r"[0-9A-Za-zÀ-ÖØ-öø-ÿ]+(?:[:/\-][0-9A-Za-zÀ-ÖØ-öø-ÿ]+)*")


def _norm(palavra):
    d = unicodedata.normalize("NFD", palavra.lower())
    return "".join(c for c in d if unicodedata.category(c) != "Mn")


def _tokenizar(texto):
    """Palavras sem acento. 'às' e 'à' viram marcadores (as_ / a_): o acento
    ajuda a separar o horário ('às 7') do artigo ('as 3 caixas')."""
    toks = []
    for m in RE_PALAVRA.finditer(texto):
        original = m.group(0)
        baixa = original.lower()
        if baixa == "às":
            n = "as_"
        elif baixa == "à":
            n = "a_"
        else:
            n = _norm(original)
        toks.append({"n": n, "o": original})
    return toks


def _menor_que_100(toks, i):
    w = toks[i]["n"]
    if w in DEZENAS:
        valor, k = DEZENAS[w], 1
        if i + 2 < len(toks) and toks[i + 1]["n"] == "e":
            u = UNIDADES.get(toks[i + 2]["n"])
            if u is not None and 1 <= u <= 9:
                valor += u
                k = 3
        return valor, k
    if w in UNIDADES:
        return UNIDADES[w], 1
    return None


def _converter_numeros(toks):
    """Troca números por extenso ('quarenta e cinco') por dígitos ('45')."""
    saida = []
    i = 0
    n = len(toks)
    while i < n:
        w = toks[i]["n"]
        r = None
        if w in ("cem", "cento"):
            valor, k = 100, 1
            if w == "cento" and i + 2 < n and toks[i + 1]["n"] == "e":
                r2 = _menor_que_100(toks, i + 2)
                if r2:
                    valor += r2[0]
                    k = 2 + r2[1]
            r = (valor, k)
        elif w in ("um", "uma"):
            prox = toks[i + 1]["n"] if i + 1 < n else ""
            ant = toks[i - 1]["n"] if i > 0 else ""
            if prox in UNIDADES_TEMPO or (
                    ant in ("a_", "as_", "as", "a") and prox in ("da", "e", "hora", "horas", "h")):
                r = (1, 1)
        else:
            r = _menor_que_100(toks, i)
        if r:
            valor, k = r
            saida.append({"n": str(valor),
                          "o": " ".join(t["o"] for t in toks[i:i + k])})
            i += k
        else:
            saida.append(toks[i])
            i += 1
    return saida


class _Frase:
    """Frase em palavras normalizadas. Cada parte reconhecida é 'consumida',
    e o que sobra vira o texto do lembrete."""

    def __init__(self, texto):
        self.toks = _converter_numeros(_tokenizar(texto))
        self.pos = []
        p = 0
        for t in self.toks:
            self.pos.append(p)
            p += len(t["n"]) + 1
        self.s = " ".join(t["n"] for t in self.toks)
        self.usados = set()

    def vista(self):
        return " ".join("#" * len(t["n"]) if i in self.usados else t["n"]
                        for i, t in enumerate(self.toks))

    def procurar(self, padrao):
        return re.search(padrao, self.vista())

    def todos(self, padrao):
        return list(re.finditer(padrao, self.vista()))

    def consumir(self, m, grupo=0):
        a, b = m.span(grupo)
        for i, (p, t) in enumerate(zip(self.pos, self.toks)):
            if p < b and p + len(t["n"]) > a:
                self.usados.add(i)


# ---------- Expressões ----------
MARC = r"(?:(?:para|pra) (?:as_|as|a_)|pras|das|as_|a_|as)"
PER = r"(?:da|de|pela|na|a_|a) (?P<per>manha|tarde|noite|madrugada)"
MES_RE = "(?:" + "|".join(MESES_NUM) + ")"
WD_RE = "(?:segunda|terca|quarta|quinta|sexta|sabado|domingo)"

RE_COLON = (r"(?:\b" + MARC + r" )?\b(?P<h>\d{1,2}):(?P<m>\d{2})\b(?: "
            + PER + r")?")
RE_HNN = (r"(?:\b" + MARC + r" )?\b(?P<h>\d{1,2})h(?P<m>\d{2})?\b(?: "
          + PER + r")?")
RE_PARA = (r"\b(?P<falta>\d{1,2}) (?:(?:para|pra) (?:as_|as|a_)|pras) "
           r"(?P<h>\d{1,2})\b")
RE_MARC_H = (r"\b(?P<mk>" + MARC + r") (?P<h>\d{1,2})\b(?P<hr> horas?)?"
             r"(?: e (?P<mi>meia|\d{1,2})(?: minutos?)?)?(?: " + PER + r")?")
RE_N_PER = r"\b(?P<h>\d{1,2}) (?:da|de|pela) (?P<per>manha|tarde|noite|madrugada)\b"
RE_PER_GLOBAL = r"\b(?:da|de|pela|na|a_|a) (?P<per>manha|tarde|noite|madrugada)\b"
RE_MEIO_DIA = r"(?:\bao )?\bmeio[ -]dia\b"
RE_MEIA_NOITE = r"(?:\b(?:a_|as_|a) )?\bmeia[ -]noite\b"

UN = r"(?:horas?|h|minutos?|mins?|segundos?|segs?)"
PARTE = r"(?:\d+ ?" + UN + r"|meia hora|um quarto de hora)"
DUR = PARTE + r"(?: e (?:meia|" + PARTE + r"))*"
RE_DUR_PREF = r"\b(?:daqui a|daqui|dentro de|de aqui a|em) (?P<dur>" + DUR + r")\b"
RE_DUR_TIMER = (r"\b(?:timer|temporizador|alarme|cronometro)s? (?:de|para|por) "
                r"(?P<dur>" + DUR + r")\b")

RE_DIARIO = r"\b(?:todo dia|todos os dias|todo santo dia|diariamente|cada dia)\b"
RE_UTEIS = r"\b(?:de segunda a sexta|dias uteis|nos dias uteis|durante a semana)\b"
RE_SEMANAL_DIA = (r"\btod[oa]s? (?:(?:as|os) )?(?P<wd>" + WD_RE
                  + r")s?(?:-feiras?|s-feiras?)?\b")
RE_SEMANAL = r"\btoda semana\b"
RE_DEPOIS_AMANHA = r"\bdepois de amanha\b"
RE_AMANHA = r"\bamanha\b"
RE_HOJE = r"\bhoje\b"
RE_DIA_SEMANA = (r"\b(?P<wd>" + WD_RE + r")(?:-feira)?(?! (?:vez|parte|via|opcao))\b")
RE_DIA_MES = r"\bdia (?P<d>\d{1,2})(?: de (?P<mes>" + MES_RE + r"))?\b"
RE_N_DE_MES = r"\b(?P<d>\d{1,2}) de (?P<mes>" + MES_RE + r")\b"
RE_BARRA = r"\b(?P<d>\d{1,2})/(?P<mo>\d{1,2})\b"

# Intenções
RE_ALARME_PAL = re.compile(r"\b(?:alarmes?|despertador|timer|temporizador|cronometro)\b")
RE_LEMBRETE_PAL = re.compile(r"\blembretes?\b")
RE_ACORDE = re.compile(r"\b(?:acorde|acorda|acordar|acorde-me|despertador)\b")
RE_FORTE = re.compile(
    r"\b(?:alarmes?|lembretes?|acorde|acorda|acordar|acorde-me|despertador|"
    r"timer|temporizador|cronometro)\b")
RE_FRACO = re.compile(
    r"\bme (?:lembr(?:e|a)|avis(?:e|a)|chame|chama)\b|\b(?:lembre|avise|chame)-me\b")
RE_CRIAR_VERBO = re.compile(
    r"\b(?:marque|marcar|coloque|colocar|programe|programar|defina|definir|"
    r"crie|criar|agende|agendar|configure|configurar|ponha|bote|faca|fazer|"
    r"adicione|adicionar|anote|quero|preciso|gostaria)\b")
RE_CANCELAR = re.compile(
    r"\b(?:cancel\w*|apag\w*|exclu\w*|remov\w*|delet\w*|desativ\w*|desligu\w*|"
    r"tire|tira|retire|esquec\w*)\b")
RE_LISTAR = re.compile(
    r"\b(?:quais|liste|listar|lista|mostre|mostrar|tenho|tem algum|tem alguma|"
    r"existe|existem|agendad\w+|marcad\w+|programad\w+|ativos?)\b")
RE_PERGUNTA = re.compile(r"^(?:o que|que|qual|quais|quando|quem|como|onde|por que|porque)\b")
RE_INFINITIVO = re.compile(r"\b(?:de|que|pra|para) \w+(?:ar|er|ir|or)\b")


# ---------- Armazenamento ----------
_trava = threading.RLock()


def _agora(agora=None):
    return (agora or datetime.now()).replace(microsecond=0)


def _carregar():
    with _trava:
        try:
            dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, ValueError):
            try:    # arquivo corrompido: guarda uma cópia e começa de novo
                os.replace(str(ARQUIVO), str(ARQUIVO) + ".bak")
            except OSError:
                pass
            return []
    itens = []
    for d in dados if isinstance(dados, list) else []:
        try:
            datetime.fromisoformat(d["quando"])
            itens.append({"id": str(d["id"]), "tipo": d["tipo"],
                          "texto": d.get("texto", ""), "quando": d["quando"],
                          "repetir": d.get("repetir")})
        except (KeyError, ValueError, TypeError):
            continue
    return itens


def _salvar(itens):
    with _trava:
        tmp = str(ARQUIVO) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(itens, f, ensure_ascii=False, indent=1)
        os.replace(tmp, str(ARQUIVO))


def _dt(item):
    return datetime.fromisoformat(item["quando"])


# ---------- Falar datas e horas ----------
def _hora_txt(h, m):
    """'às 7 horas e 30 minutos da manhã', 'ao meio-dia', 'à meia-noite'."""
    minutos = ""
    if m:
        minutos = " e %d minuto%s" % (m, "" if m == 1 else "s")
    if h == 0:
        return "à meia-noite" + minutos
    if h == 12:
        return "ao meio-dia" + minutos
    h12 = h % 12 or 12
    if h < 5:
        periodo = "da madrugada"
    elif h < 12:
        periodo = "da manhã"
    elif h < 18:
        periodo = "da tarde"
    else:
        periodo = "da noite"
    prefixo = "à" if h12 == 1 else "às"
    return "%s %d hora%s%s %s" % (prefixo, h12, "" if h12 == 1 else "s",
                                  minutos, periodo)


def _dia_txt(q, agora):
    delta = (q.date() - agora.date()).days
    if delta == 0:
        return "hoje"
    if delta == 1:
        return "amanhã"
    if delta == 2:
        return "depois de amanhã"
    if 3 <= delta <= 6:
        return DIAS[q.weekday()]
    return "o dia %d de %s" % (q.day, MESES[q.month - 1])


def _quando_txt(q, repetir, agora):
    hora = _hora_txt(q.hour, q.minute)
    if repetir == "diario":
        return "todos os dias " + hora
    if repetir == "uteis":
        return "de segunda a sexta " + hora
    if repetir == "semanal":
        return ("todo " if q.weekday() >= 5 else "toda ") + DIAS[q.weekday()] + " " + hora
    return "para %s %s" % (_dia_txt(q, agora), hora)


def _duracao_txt(delta):
    seg = int(delta.total_seconds())
    h, resto = divmod(seg, 3600)
    m, s = divmod(resto, 60)
    partes = []
    if h:
        partes.append("%d hora%s" % (h, "" if h == 1 else "s"))
    if m:
        partes.append("%d minuto%s" % (m, "" if m == 1 else "s"))
    if s:
        partes.append("%d segundo%s" % (s, "" if s == 1 else "s"))
    if len(partes) > 1:
        return ", ".join(partes[:-1]) + " e " + partes[-1]
    return partes[0] if partes else "0 segundos"


def _descricao(item, agora):
    q = _dt(item)
    nome = "Alarme" if item["tipo"] == "alarme" else "Lembrete"
    base = "%s %s" % (nome, _quando_txt(q, item.get("repetir"), agora))
    texto = item.get("texto") or ""
    if texto and texto not in TEXTOS_PADRAO:
        base += ": " + texto
    return base


# ---------- Reconhecer horário, data e repetição ----------
def _duracao(txt):
    total = timedelta()
    if "meia hora" in txt:
        total += timedelta(minutes=30)
        txt = txt.replace("meia hora", " ")
    if "um quarto de hora" in txt:
        total += timedelta(minutes=15)
        txt = txt.replace("um quarto de hora", " ")
    for m in re.finditer(r"(\d+) ?(horas?|h|minutos?|mins?|segundos?|segs?)\b", txt):
        n, u = int(m.group(1)), m.group(2)
        if u.startswith("h"):
            total += timedelta(hours=n)
        elif u.startswith("m"):
            total += timedelta(minutes=n)
        else:
            total += timedelta(seconds=n)
    if re.search(r"horas? e meia\b", txt):
        total += timedelta(minutes=30)
    return total


def _montar_hora(h, m, per):
    if h > 23 or m > 59:
        return {"erro": True}
    h_raw = h
    ambiguo = False
    if per == "manha" or per == "madrugada":
        h = 0 if h == 12 else h
    elif per == "tarde":
        h = h + 12 if h < 12 else h
    elif per == "noite":
        if 1 <= h < 12:
            h += 12
        elif h == 12:
            h = 0
    elif 1 <= h <= 11:
        ambiguo = True
    return {"h": h, "m": m, "h_raw": h_raw, "ambiguo": ambiguo}


def _achar_hora(f, bare_ok):
    """Procura um horário na frase. Devolve dict (ou {'erro': True}) ou None."""
    m = f.procurar(RE_MEIO_DIA)
    if m:
        f.consumir(m)
        return {"h": 12, "m": 0, "h_raw": 12, "ambiguo": False}
    m = f.procurar(RE_MEIA_NOITE)
    if m:
        f.consumir(m)
        return {"h": 0, "m": 0, "h_raw": 0, "ambiguo": False}

    for padrao in (RE_COLON, RE_HNN):
        m = f.procurar(padrao)
        if m:
            f.consumir(m)
            return _montar_hora(int(m.group("h")), int(m.group("m") or 0), m.group("per"))

    m = f.procurar(RE_PARA)
    if m:
        f.consumir(m)
        total = int(m.group("h")) * 60 - int(m.group("falta"))
        if total < 0:
            return {"erro": True}
        return _montar_hora(total // 60, total % 60, None)

    for m in f.todos(RE_MARC_H):
        mk = m.group("mk")
        sem_acento = mk in ("as", "das", "pras") or mk.endswith(" as")
        solto = not (m.group("hr") or m.group("mi") or m.group("per"))
        if solto and sem_acento and not bare_ok:
            continue        # "as 3 caixas": sem acento e sem "horas" não é horário
        mi = m.group("mi")
        minutos = 30 if mi == "meia" else int(mi) if mi else 0
        f.consumir(m)
        return _montar_hora(int(m.group("h")), minutos, m.group("per"))

    m = f.procurar(RE_N_PER)
    if m:
        f.consumir(m)
        return _montar_hora(int(m.group("h")), 0, m.group("per"))
    return None


def _achar_periodo_solto(f, hora):
    """'amanhã de manhã às 7': o período pode vir longe do número."""
    if hora and hora.get("ambiguo"):
        m = f.procurar(RE_PER_GLOBAL)
        if m:
            f.consumir(m)
            return _montar_hora(hora["h_raw"], hora["m"], m.group("per"))
    return hora


def _achar_recorrencia(f):
    """Devolve (repeticao, spec_de_dia_da_semana)."""
    m = f.procurar(RE_UTEIS)
    if m:
        f.consumir(m)
        return "uteis", None
    m = f.procurar(RE_DIARIO)
    if m:
        f.consumir(m)
        return "diario", None
    m = f.procurar(RE_SEMANAL_DIA)
    if m:
        f.consumir(m)
        return "semanal", {"tipo": "sem", "wd": DIAS_NUM[m.group("wd")]}
    m = f.procurar(RE_SEMANAL)
    if m:
        f.consumir(m)
        return "semanal", None
    return None, None


def _achar_data(f):
    m = f.procurar(RE_DEPOIS_AMANHA)
    if m:
        f.consumir(m)
        return {"tipo": "rel", "dias": 2}
    m = f.procurar(RE_AMANHA)
    if m:
        f.consumir(m)
        return {"tipo": "rel", "dias": 1}
    m = f.procurar(RE_HOJE)
    if m:
        f.consumir(m)
        return {"tipo": "rel", "dias": 0}
    m = f.procurar(RE_DIA_SEMANA)
    if m:
        f.consumir(m)
        return {"tipo": "sem", "wd": DIAS_NUM[m.group("wd")]}
    m = f.procurar(RE_DIA_MES)
    if m:
        f.consumir(m)
        mes = MESES_NUM[m.group("mes")] if m.group("mes") else None
        return {"tipo": "dia", "dia": int(m.group("d")), "mes": mes}
    m = f.procurar(RE_N_DE_MES)
    if m:
        f.consumir(m)
        return {"tipo": "dia", "dia": int(m.group("d")), "mes": MESES_NUM[m.group("mes")]}
    m = f.procurar(RE_BARRA)
    if m and 1 <= int(m.group("mo")) <= 12:
        f.consumir(m)
        return {"tipo": "dia", "dia": int(m.group("d")), "mes": int(m.group("mo"))}
    return None


def _resolver(agora, spec, rec, hora, prefere_manha):
    """Descobre o datetime (sempre no futuro) a partir de dia + horário."""
    h, m, ambiguo = hora["h"], hora["m"], hora["ambiguo"]
    hoje = agora.date()
    so_hoje = spec is not None and spec["tipo"] == "rel" and spec["dias"] == 0
    heuristica = rec is not None or (spec is not None and not so_hoje)
    if ambiguo:
        if prefere_manha:
            opcoes = [h]
        elif heuristica:
            opcoes = [h + 12] if h <= 6 else [h]    # 1-6: tarde; 7-11: manhã
        else:
            opcoes = [h, h + 12]
    else:
        opcoes = [h]

    def comb(d, o):
        return datetime.combine(d, time(o, m))

    if spec is None:
        cands = [comb(hoje + timedelta(days=k), o) for k in (0, 1) for o in opcoes]
        return min(c for c in cands if c > agora)

    if spec["tipo"] == "rel":
        d = hoje + timedelta(days=spec["dias"])
        cands = [c for c in (comb(d, o) for o in opcoes) if c > agora]
        if not cands:
            raise _Erro("Esse horário de hoje já passou.")
        return min(cands)

    o = opcoes[0]
    if spec["tipo"] == "sem":
        for k in range(0, 8):
            d = hoje + timedelta(days=k)
            if d.weekday() == spec["wd"] and comb(d, o) > agora:
                return comb(d, o)
    elif spec["mes"]:
        for ano in (agora.year, agora.year + 1):
            try:
                d = date(ano, spec["mes"], spec["dia"])
            except ValueError:
                continue
            if comb(d, o) > agora:
                return comb(d, o)
    else:
        for k in range(0, 14):
            mes0 = agora.month - 1 + k
            try:
                d = date(agora.year + mes0 // 12, mes0 % 12 + 1, spec["dia"])
            except ValueError:
                continue
            if comb(d, o) > agora:
                return comb(d, o)
    raise _Erro("Não consegui entender essa data.")


def _radical(p):
    if len(p) > 4 and p.endswith("s"):
        p = p[:-1]
    return p[:6]


def _limpar_texto(f):
    """O que sobra da frase, sem as palavras de comando, vira o texto do aviso."""
    toks = f.toks
    drop = set(f.usados)
    for i, t in enumerate(toks):
        w = t["n"]
        if w in CMD:
            drop.add(i)
            if w in SUBSTANTIVOS_CMD and i > 0 and toks[i - 1]["n"] in ARTIGOS:
                drop.add(i - 1)
            if w in VERBOS_CMD and i > 0 and toks[i - 1]["n"] == "me":
                drop.add(i - 1)
    resto = [t for i, t in enumerate(toks) if i not in drop]
    while resto and resto[0]["n"] in LIDERES:
        resto.pop(0)
    while resto and resto[-1]["n"] in FINAIS:
        resto.pop()
    palavras = [t["o"].strip(".,;:!?") for t in resto]
    return " ".join(p for p in palavras if p)


# ---------- Interpretar ----------
def parece_pedido(texto):
    """Verificação rápida (usada para bloquear no celular)."""
    s = _Frase(texto).s
    return bool(RE_FORTE.search(s) or RE_FRACO.search(s))


def interpretar(texto, agora=None):
    """Devolve None se a frase não é sobre alarmes/lembretes. Senão um dict:
    {'acao': 'criar'|'listar'|'cancelar'|'erro'|'resposta', ...}"""
    agora = _agora(agora)
    f = _Frase(texto)
    s = f.s
    if not (RE_FORTE.search(s) or RE_FRACO.search(s)):
        return None
    tem_nome = bool(RE_ALARME_PAL.search(s) or RE_LEMBRETE_PAL.search(s))
    verbo = bool(RE_CRIAR_VERBO.search(s) or RE_FRACO.search(s) or RE_ACORDE.search(s))
    try:
        if tem_nome and not verbo:
            if RE_CANCELAR.search(s):
                return _cancelar(f, agora)
            if RE_LISTAR.search(s):
                return {"acao": "listar", "filtro": _filtro_tipo(s)}
            if texto.strip().endswith("?") or RE_PERGUNTA.search(s):
                return None         # "o que é um alarme?"
        return _criar(f, agora, verbo)
    except _Erro as e:
        return {"acao": "erro", "texto": str(e)}


def _criar(f, agora, verbo):
    s = f.s
    prefere_manha = bool(RE_ACORDE.search(s))
    forte_alarme = bool(RE_ALARME_PAL.search(s) or prefere_manha)

    delta = None
    rec, spec, hora = None, None, None
    m = f.procurar(RE_DUR_PREF) or f.procurar(RE_DUR_TIMER)
    if m:
        delta = _duracao(m.group("dur"))
        f.consumir(m)
    else:
        rec, spec = _achar_recorrencia(f)
        if spec is None:
            spec = _achar_data(f)
        hora = _achar_hora(f, bare_ok=forte_alarme)
        hora = _achar_periodo_solto(f, hora)
        if hora and hora.get("erro"):
            raise _Erro("Não entendi esse horário.")

    if delta is None and hora is None:
        if spec or rec:
            raise _Erro("A que horas devo avisar?")
        fraco_infinitivo = bool(RE_FRACO.search(s) and RE_INFINITIVO.search(s))
        if verbo and (not RE_FRACO.search(s) or fraco_infinitivo):
            raise _Erro("Não entendi quando. Diga, por exemplo, às 7 horas "
                        "ou daqui a 10 minutos.")
        return None

    if delta is not None:
        if delta.total_seconds() <= 0:
            raise _Erro("Não entendi o tempo.")
        if delta > timedelta(days=366):
            raise _Erro("Esse prazo está longe demais.")
        quando = agora + delta
        quando_txt = "daqui a " + _duracao_txt(delta)
    else:
        quando = _resolver(agora, spec, rec, hora, prefere_manha)
        if rec == "uteis":
            while quando.weekday() >= 5:
                quando += timedelta(days=1)
        quando_txt = _quando_txt(quando, rec, agora)

    texto = _limpar_texto(f)
    if not texto:
        if prefere_manha:
            texto = TEXTO_ACORDAR
        elif re.search(r"\b(?:timer|temporizador|cronometro)\b", s):
            texto = TEXTO_TIMER
    tipo = "alarme" if (RE_ALARME_PAL.search(s) or prefere_manha) else "lembrete"

    nome = "Alarme" if tipo == "alarme" else "Lembrete"
    confirmacao = "Certo. %s %s%s." % (
        nome, "marcado " if delta is None and rec is None else "", quando_txt)
    if delta is not None:
        confirmacao = "Certo. %s %s." % (nome, quando_txt)
    elif rec is not None:
        confirmacao = "Certo. %s marcado, %s." % (nome, quando_txt)
    if texto and texto not in TEXTOS_PADRAO:
        confirmacao = confirmacao[:-1] + ": " + texto + "."
    return {"acao": "criar", "tipo": tipo, "texto": texto,
            "quando": quando.isoformat(timespec="seconds"),
            "repetir": rec, "confirmacao": confirmacao}


def _filtro_tipo(s):
    """'alarme', 'lembrete' ou None (a frase fala dos dois ou de nenhum)."""
    if RE_ALARME_PAL.search(s) and not RE_LEMBRETE_PAL.search(s):
        return "alarme"
    if RE_LEMBRETE_PAL.search(s) and not RE_ALARME_PAL.search(s):
        return "lembrete"
    return None


def _cancelar(f, agora):
    s = f.s
    itens = _carregar()
    filtro = _filtro_tipo(s)
    pool = [i for i in itens if filtro is None or i["tipo"] == filtro]
    nome = filtro or "alarme ou lembrete"
    if not pool:
        return {"acao": "resposta", "texto": "Você não tem nenhum %s agendado." % nome}
    if re.search(r"\b(?:todos?|todas?|tudo)\b", s):
        return {"acao": "cancelar", "ids": [i["id"] for i in pool]}

    cands = pool
    hora = _achar_hora(f, bare_ok=True)
    if hora and not hora.get("erro"):
        def bate(item):
            q = _dt(item)
            if q.minute != hora["m"]:
                return False
            if hora["ambiguo"]:
                return q.hour % 12 == hora["h"] % 12
            return q.hour == hora["h"]
        cands = [i for i in pool if bate(i)]
    else:
        drop = set(f.usados)
        palavras = [_radical(t["n"]) for i, t in enumerate(f.toks)
                    if i not in drop and t["n"] not in CMD
                    and t["n"] not in STOP_CANCELAR and len(t["n"]) >= 3
                    and not RE_CANCELAR.fullmatch(t["n"])
                    and t["n"] not in ("alarme", "alarmes", "lembrete", "lembretes")]
        if palavras:
            cands = [i for i in pool
                     if any(p in [_radical(x) for x in _norm(i["texto"]).split()]
                            for p in palavras)]
    if not cands:
        return {"acao": "resposta", "texto": "Não encontrei esse aviso. Diga o horário "
                "ou uma palavra do aviso, por exemplo: cancele o alarme das 7."}
    if len(cands) > 1:
        lista = "; ".join(_descricao(i, agora) for i in cands[:4])
        return {"acao": "resposta",
                "texto": "Qual deles? Você tem: %s. Diga o horário ou uma palavra "
                         "do aviso, por exemplo: cancele o alarme das 7." % lista}
    return {"acao": "cancelar", "ids": [cands[0]["id"]]}


# ---------- Executar ----------
def executar(cmd, agora=None):
    """Executa o comando devolvido por interpretar() e devolve a frase para falar."""
    agora = _agora(agora)
    acao = cmd["acao"]
    if acao in ("erro", "resposta"):
        return cmd["texto"]

    with _trava:
        itens = _carregar()
        if acao == "criar":
            for it in itens:
                if (it["quando"] == cmd["quando"] and it["tipo"] == cmd["tipo"]
                        and it["texto"] == cmd["texto"]):
                    return "Esse aviso já está agendado."
            itens.append({"id": uuid.uuid4().hex[:8], "tipo": cmd["tipo"],
                          "texto": cmd["texto"], "quando": cmd["quando"],
                          "repetir": cmd["repetir"]})
            _salvar(itens)
            return cmd["confirmacao"]

        if acao == "listar":
            filtro = cmd.get("filtro")
            if filtro:
                itens = [i for i in itens if i["tipo"] == filtro]
            if not itens:
                return "Você não tem nenhum %s agendado." % (filtro or "alarme ou lembrete")
            itens.sort(key=lambda i: i["quando"])
            linhas = [_descricao(i, agora) for i in itens[:5]]
            resto = len(itens) - len(linhas)
            texto = "Você tem %d agendado%s: %s." % (
                len(itens), "" if len(itens) == 1 else "s", "; ".join(linhas))
            if resto > 0:
                texto += " E mais %d." % resto
            return texto

        if acao == "cancelar":
            ids = set(cmd["ids"])
            removidos = [i for i in itens if i["id"] in ids]
            _salvar([i for i in itens if i["id"] not in ids])
            if len(removidos) == 1:
                return "Cancelei. %s." % _descricao(removidos[0], agora)
            return "Cancelei %d avisos." % len(removidos)
    return "Não entendi o pedido."


# ---------- Disparo ----------
def _passo(q, repetir):
    q += timedelta(days=7 if repetir == "semanal" else 1)
    if repetir == "uteis":
        while q.weekday() >= 5:
            q += timedelta(days=1)
    return q


def coletar_vencidos(agora=None):
    """Avisos que já chegaram na hora. Devolve [(item, perdido)].
    'perdido' = passou há mais de TOLERANCIA_MIN (o Jarvis estava fechado).
    Avisos repetidos são reagendados; os demais saem da lista."""
    agora = _agora(agora)
    saida = []
    with _trava:
        itens = _carregar()
        restantes, mudou = [], False
        for it in itens:
            q = _dt(it)
            if q > agora:
                restantes.append(it)
                continue
            mudou = True
            atraso = (agora - q).total_seconds()
            saida.append((dict(it), atraso > TOLERANCIA_MIN * 60))
            if it.get("repetir"):
                novo = dict(it)
                proximo = q
                for _ in range(10000):
                    proximo = _passo(proximo, it["repetir"])
                    if proximo > agora:
                        break
                novo["quando"] = proximo.isoformat(timespec="seconds")
                restantes.append(novo)
        if mudou:
            _salvar(restantes)
    return saida


def adiar(item, minutos=SONECA_MIN, agora=None):
    """Cria uma cópia do aviso (sem repetição) para daqui a alguns minutos."""
    agora = _agora(agora)
    with _trava:
        itens = _carregar()
        itens.append({"id": uuid.uuid4().hex[:8], "tipo": item["tipo"],
                      "texto": item.get("texto", ""),
                      "quando": (agora + timedelta(minutes=minutos)).isoformat(timespec="seconds"),
                      "repetir": None})
        _salvar(itens)


ABREV = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def resumo_curto(item, agora=None):
    """Duas linhas para a lista da janela: ('Alarme · amanhã 07:00', 'texto')."""
    agora = _agora(agora)
    q = _dt(item)
    rec = item.get("repetir")
    if rec == "diario":
        dia = "todo dia"
    elif rec == "uteis":
        dia = "seg a sex"
    elif rec == "semanal":
        dia = "toda " + ABREV[q.weekday()]
    else:
        delta = (q.date() - agora.date()).days
        if delta == 0:
            dia = "hoje"
        elif delta == 1:
            dia = "amanhã"
        elif 2 <= delta <= 6:
            dia = "%s %s" % (ABREV[q.weekday()], q.strftime("%d/%m"))
        else:
            dia = q.strftime("%d/%m/%Y")
    nome = "Alarme" if item["tipo"] == "alarme" else "Lembrete"
    texto = item.get("texto") or ""
    return "%s · %s %s" % (nome, dia, q.strftime("%H:%M")), ("" if texto in TEXTOS_PADRAO else texto)


def listar(agora=None):
    """Avisos agendados em ordem de horário, prontos para mostrar na janela."""
    agora = _agora(agora)
    saida = []
    for it in sorted(_carregar(), key=lambda i: i["quando"]):
        titulo, detalhe = resumo_curto(it, agora)
        saida.append({**it, "titulo": titulo, "detalhe": detalhe})
    return saida


def remover(id_aviso):
    """Apaga um aviso pelo id. Devolve True se existia."""
    with _trava:
        itens = _carregar()
        restantes = [i for i in itens if i["id"] != id_aviso]
        if len(restantes) == len(itens):
            return False
        _salvar(restantes)
        return True


def texto_aviso(item):
    texto = (item.get("texto") or "").strip(" .")
    if item["tipo"] == "alarme":
        return "Alarme: %s." % texto if texto else "Alarme."
    return "Lembrete: %s." % texto if texto else "Lembrete: o horário marcado chegou."


def frase_falada(item):
    return "Atenção. " + texto_aviso(item)


if __name__ == "__main__":
    print("Teste de frases (não grava nada). Digite 'sair' para encerrar.")
    while True:
        try:
            frase = input("\n> ")
        except (EOFError, KeyboardInterrupt):
            break
        if frase.strip().lower() == "sair":
            break
        cmd = interpretar(frase)
        if cmd is None:
            print("(não é sobre alarmes ou lembretes)")
        elif cmd["acao"] == "criar":
            print(cmd["confirmacao"], "|", cmd["quando"], "|", cmd["tipo"],
                  "|", repr(cmd["texto"]), "|", cmd["repetir"])
        else:
            print(cmd)
