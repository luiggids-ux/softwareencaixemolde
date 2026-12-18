# -*- coding: utf-8 -*-
"""Leitura do tamanho, do lado (DIR/ESQ) e do grupo pelo nome do arquivo (igual ao script)."""
import re

TAMANHOS = ["2", "4", "6", "8", "10", "12", "14", "PP", "P", "M", "G", "GG", "EG",
            "G1", "G2", "G3", "G4", "G5", "G6", "G7"]
# ordem da fila: do maior para o menor (16 = PP)
ORDEM_TAM = ["G7", "G6", "G5", "G4", "G3", "G2", "G1", "XGG", "EGG", "XG", "EG", "GG", "G", "M", "P", "PP",
             "14", "12", "10", "8", "6", "4", "2"]

_DE = "\u00C1\u00C0\u00C2\u00C3\u00C4\u00C9\u00C8\u00CA\u00CB\u00CD\u00CC\u00CE\u00CF\u00D3\u00D2\u00D4\u00D5\u00D6\u00DA\u00D9\u00DB\u00DC\u00C7"
_PA = "AAAAAEEEEIIIIOOOOOUUUUC"
_TAB = {ord(a): b for a, b in zip(_DE, _PA)}

LADOS = ("DIR", "ESQ", "DIREITA", "ESQUERDA", "D", "E")


def normalizar(t):
    return str(t).upper().translate(_TAB)


def palavras(nome):
    return re.split(r"[^A-Z0-9]+", normalizar(nome))


def tem_palavra(ps, lista):
    return any(p in lista for p in ps)


def tam_padrao(t):
    t = normalizar(str(t).strip())
    return "PP" if t == "16" else t


def ordem_tam(t):
    t = tam_padrao(t)
    try:
        return ORDEM_TAM.index(t)
    except ValueError:
        return len(ORDEM_TAM)


def detectar(nome):
    ps = palavras(nome)
    tam = ""
    for w in reversed(ps):
        if w != "" and ordem_tam(w) < len(ORDEM_TAM):
            tam = tam_padrao(w)
            break
    por = 1
    tem_lado = tem_palavra(ps, LADOS)
    if tem_palavra(ps, ("MANGA", "MANGAS")) and not tem_lado:
        por = 2
    # "NOME DO JOGADOR - frente M": camisa personalizada, 1 de cada
    personal = " - " in str(nome)
    if tem_palavra(ps, ("DIR", "DIREITA", "D")):
        lado = "D"
    elif tem_palavra(ps, ("ESQ", "ESQUERDA", "E")):
        lado = "E"
    else:
        lado = ""
    base = re.sub(r" #\d+$", "", str(nome))
    if " - " in base:
        base = base[base.rfind(" - ") + 3:]
    g = []
    for w in palavras(base):
        if w == "" or w == tam or (tam == "PP" and w == "16"):
            continue
        if w in LADOS:
            continue
        g.append(w)
    return {"tam": tam, "por": por, "personal": personal, "lado": lado, "grupo": " ".join(g) + "|" + tam}


def base_giro(nome):
    """Nome do molde sem tamanho e sem jogador, com DIR/ESQ (para lembrar quais moldes ficam girados)."""
    d = detectar(nome)
    g = d["grupo"]
    return g[:g.rfind("|")] + (" DIR" if d["lado"] == "D" else (" ESQ" if d["lado"] == "E" else ""))
