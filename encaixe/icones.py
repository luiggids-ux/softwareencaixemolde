# -*- coding: utf-8 -*-
"""Icones desenhados pelo programa (sem arquivos de imagem): girar, tirar o giro e lixeira."""
import math

from PIL import Image, ImageDraw

AZUL = (29, 53, 87, 255)
VERMELHO = (200, 30, 30, 255)
CINZA = (95, 95, 95, 255)


def _seta_circular(d, s, cor):
    """Seta em circulo (como o simbolo de girar)."""
    m = s * 0.2
    lw = max(2, int(s * 0.1))
    caixa = (m, m, s - m, s - m)
    d.arc(caixa, start=-60, end=230, fill=cor, width=lw)
    # ponta da seta no fim do arco (230 graus)
    cx = cy = s / 2.0
    r = (s - 2 * m) / 2.0
    a = math.radians(230)
    px, py = cx + r * math.cos(a), cy + r * math.sin(a)
    # tangente no sentido do arco (horario na tela)
    tx, ty = -math.sin(a), math.cos(a)
    nx, ny = math.cos(a), math.sin(a)
    t = s * 0.2
    pts = [(px + tx * t * 1.1, py + ty * t * 1.1),
           (px + nx * t * 0.9 - tx * t * 0.2, py + ny * t * 0.9 - ty * t * 0.2),
           (px - nx * t * 0.9 - tx * t * 0.2, py - ny * t * 0.9 - ty * t * 0.2)]
    d.polygon(pts, fill=cor)


def _final(img, tam):
    return img.resize((tam, tam), Image.Resampling.LANCZOS)


def girar(tam=22, cor=AZUL):
    s = tam * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    _seta_circular(ImageDraw.Draw(img), s, cor)
    return _final(img, tam)


def tirar_giro(tam=22):
    s = tam * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    _seta_circular(d, s, CINZA)
    lw = max(3, int(s * 0.11))
    a, b = s * 0.34, s * 0.66
    d.line((a, a, b, b), fill=VERMELHO, width=lw)
    d.line((a, b, b, a), fill=VERMELHO, width=lw)
    return _final(img, tam)


def lixeira(tam=22):
    s = tam * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cor = VERMELHO
    lw = max(2, int(s * 0.07))
    # tampa e alca
    d.rectangle((s * 0.18, s * 0.2, s * 0.82, s * 0.2 + lw * 1.4), fill=cor)
    d.rectangle((s * 0.4, s * 0.1, s * 0.6, s * 0.2), outline=cor, width=lw)
    # corpo
    d.polygon([(s * 0.25, s * 0.3), (s * 0.75, s * 0.3), (s * 0.7, s * 0.9), (s * 0.3, s * 0.9)], outline=cor, width=lw)
    for x in (0.4, 0.5, 0.6):
        d.line((s * x, s * 0.4, s * x, s * 0.8), fill=cor, width=max(2, lw - 1))
    return _final(img, tam)


def tesoura(tam=22, cor=AZUL):
    """Separar pecas: tesoura."""
    s = tam * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    lw = max(3, int(s * 0.09))
    # laminas cruzadas
    d.line((s * 0.30, s * 0.62, s * 0.82, s * 0.12), fill=cor, width=lw)
    d.line((s * 0.70, s * 0.62, s * 0.18, s * 0.12), fill=cor, width=lw)
    # aneis
    r = s * 0.14
    for cx in (0.26, 0.74):
        d.ellipse((s * cx - r, s * 0.76 - r, s * cx + r, s * 0.76 + r), outline=cor, width=lw)
    return _final(img, tam)
