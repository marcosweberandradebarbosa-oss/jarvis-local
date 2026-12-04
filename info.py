import re, unicodedata, webbrowser
from datetime import datetime
from urllib.parse import quote_plus
import requests

# ---------- AJUSTES ----------
CIDADE = "Salinas"      # nome falado nas respostas
LATITUDE = -16.17       # confira no Google Maps (clique direito no mapa mostra as coordenadas)
LONGITUDE = -42.29
# -----------------------------

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
        "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]

CODIGOS = {
    0: "céu limpo", 1: "céu quase limpo", 2: "parcialmente nublado", 3: "nublado",
    45: "com neblina", 48: "com neblina",
    51: "com garoa fraca", 53: "com garoa", 55: "com garoa forte",
    56: "com garoa congelante", 57: "com garoa congelante",
    61: "com chuva fraca", 63: "com chuva", 65: "com chuva forte",
    66: "com chuva congelante", 67: "com chuva congelante",
    71: "com neve fraca", 73: "com neve", 75: "com neve forte", 77: "com neve",
    80: "com pancadas de chuva fracas", 81: "com pancadas de chuva",
    82: "com pancadas de chuva fortes", 85: "com neve", 86: "com neve forte",
    95: "com trovoadas", 96: "com trovoadas e granizo", 99: "com trovoadas e granizo",
}

PEDE_HORA = ("que horas", "qual a hora", "qual e a hora", "horas sao",
             "me diga as horas", "me diz as horas", "hora atual")
PEDE_DATA = ("que dia e hoje", "qual e a data", "data de hoje", "dia da semana",
             "em que dia estamos", "que data e hoje")
PEDE_CLIMA = ("clima", "temperatura", "previsao do tempo", "vai chover", "chuva",
              "como esta o tempo", "como ta o tempo", "tempo hoje", "tempo amanha",
              "esta frio", "esta calor")


def normalizar(texto):
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]", " ", texto)


def _hora():
    agora = datetime.now()
    h, m = agora.hour, agora.minute
    if h == 0:
        parte, verbo = "meia-noite", "É"
    elif h == 12:
        parte, verbo = "meio-dia", "É"
    elif h == 1:
        parte, verbo = "1 hora", "É"
    else:
        parte, verbo = f"{h} horas", "São"
    if m == 0:
        return f"{verbo} {parte}."
    return f"{verbo} {parte} e {m} minuto{'s' if m != 1 else ''}."


def _data():
    a = datetime.now()
    return f"Hoje é {DIAS[a.weekday()]}, {a.day} de {MESES[a.month - 1]} de {a.year}."


def _clima(amanha=False):
    try:
        r = requests.get("https://api.open-meteo.com/v1/forecast", params={
            "latitude": LATITUDE, "longitude": LONGITUDE,
            "current": "temperature_2m,apparent_temperature,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,"
                     "precipitation_probability_max,weather_code",
            "timezone": "auto", "forecast_days": 2}, timeout=8).json()
        d = r["daily"]
        i = 1 if amanha else 0
        maxima = round(d["temperature_2m_max"][i])
        minima = round(d["temperature_2m_min"][i])
        chuva = d["precipitation_probability_max"][i]
        chuva = 0 if chuva is None else round(chuva)
        desc = CODIGOS.get(d["weather_code"][i], "")
        if amanha:
            return (f"Amanhã em {CIDADE}: {desc}, máxima de {maxima} graus e mínima de "
                    f"{minima}, com {chuva} por cento de chance de chuva.")
        c = r["current"]
        agora = CODIGOS.get(c["weather_code"], "")
        return (f"Em {CIDADE} agora faz {round(c['temperature_2m'])} graus, sensação de "
                f"{round(c['apparent_temperature'])}, {agora}. Hoje a máxima é {maxima} e a "
                f"mínima {minima}, com {chuva} por cento de chance de chuva.")
    except Exception:
        return "Não consegui consultar o clima. Confira a internet."


def _pesquisa(texto):
    m = re.search(r"\b(pesquis|busc|procur)\w*\s*(.*)", texto, re.IGNORECASE)
    if not m:
        return None
    consulta = m.group(2).strip(" .,?!")
    destino = "google"
    alvo = re.search(r"\b(?:no|na|pelo|pela)\s+(google|youtube|internet|brave|navegador)\b", consulta, re.IGNORECASE)
    if alvo:
        if alvo.group(1).lower() == "youtube":
            destino = "youtube"
        consulta = consulta[:alvo.start()] + " " + consulta[alvo.end():]
    consulta = re.sub(r"\s+", " ", consulta).strip()
    consulta = re.sub(r"^(por|sobre|a respeito de)\s+", "", consulta, flags=re.IGNORECASE)
    consulta = re.sub(r"\s+(pra|para)\s+mim$", "", consulta, flags=re.IGNORECASE)
    consulta = consulta.strip(" .,?!")

    if not consulta:
        webbrowser.open("https://www.youtube.com" if destino == "youtube"
                        else "https://www.google.com")
        return "Abrindo o YouTube." if destino == "youtube" else "Abrindo o Google."
    if destino == "youtube":
        webbrowser.open("https://www.youtube.com/results?search_query=" + quote_plus(consulta))
        return f"Pesquisando {consulta} no YouTube."
    webbrowser.open("https://www.google.com/search?q=" + quote_plus(consulta))
    return f"Pesquisando {consulta} no Google."


def tentar_info(texto):
    """Devolve a resposta se o pedido é pesquisa, hora, data ou clima. Senão, None."""
    t = normalizar(texto)
    if re.search(r"\b(pesquis|busc|procur)", t):
        return _pesquisa(texto)
    if any(f in t for f in PEDE_HORA):
        return _hora()
    if any(f in t for f in PEDE_DATA):
        return _data()
    if any(f in t for f in PEDE_CLIMA):
        return _clima(amanha="amanha" in t)
    return None