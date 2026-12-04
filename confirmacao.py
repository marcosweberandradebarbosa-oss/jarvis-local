import re, unicodedata

# Palavras que contam como "sim" e como "não".
# Se aparecer qualquer palavra de "não", ela vence ("não pode" = não).
SIM = {"sim", "pode", "podes", "envia", "enviar", "manda", "mandar", "isso",
       "confirma", "confirmo", "confirmar", "claro", "positivo", "certo",
       "ok", "okay", "uhum", "aham", "vai", "beleza", "correto", "exato"}
NAO = {"nao", "cancela", "cancelar", "errado", "negativo", "pare", "esquece",
       "esqueca", "nunca", "jamais", "descarta", "descartar", "nope"}


def normalizar(texto):
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]", " ", texto)


def interpretar_resposta(texto):
    """True = sim, False = não, None = não deu para entender."""
    palavras = set(normalizar(texto).split())
    if palavras & NAO:
        return False
    if palavras & SIM:
        return True
    return None
