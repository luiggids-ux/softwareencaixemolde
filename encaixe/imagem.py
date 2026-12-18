# -*- coding: utf-8 -*-
"""Leitura dos JPEG: abre, deixa em 200 DPI, tira o branco de fora do contorno e le o formato da peca."""
import os

import numpy as np
from PIL import Image
from scipy import ndimage

from . import perfil_cor
from .calculo import CELULA, DPI

Image.MAX_IMAGE_PIXELS = None
LIMIAR = 235          # abaixo disso (0 = preto, 255 = branco) conta como parte da peca


class Molde(object):
    """Um JPEG ja preparado: pixels guardados num arquivo temporario (para nao lotar a memoria)."""

    def __init__(self):
        self.nome = ""
        self.arquivo = ""
        self.lpx = 0
        self.hpx = 0
        self.topo = []
        self.base = []
        self.caminho_rgba = ""
        self.aviso = ""
        self.cor = ""

    def pixels(self):
        """(rgb, alfa) em memoria mapeada, so lidos quando precisa."""
        a = np.load(self.caminho_rgba, mmap_mode="r")
        return a


def _abrir(caminho, icc_destino, deitar):
    img = Image.open(caminho)
    img.load()
    dpi = img.info.get("dpi", (72, 72))
    try:
        res = float(dpi[0]) or 72.0
    except Exception:
        res = 72.0
    icc = img.info.get("icc_profile")
    cor = ""
    if icc and img.mode in ("RGB", "CMYK"):
        img, cor = perfil_cor.converter_para_adobe(img, icc, icc_destino)
    elif not icc:
        cor = "sem perfil no JPEG: usado como Adobe RGB (sem converter)"
    if img.mode != "RGB":
        img = img.convert("RGB")
    # "Deitar 90" marcado: a peca vira deitada aqui (horario), antes de tirar o branco
    if deitar:
        img = img.transpose(Image.Transpose.ROTATE_270)
    if abs(res - DPI) > 0.01:
        w = int(round(img.width * DPI / res))
        h = int(round(img.height * DPI / res))
        img = img.resize((max(1, w), max(1, h)), Image.Resampling.BICUBIC)
    return img, cor


def perfil_de_tinta(tinta):
    """tinta: matriz booleana (True = peca). Mapa reduzido (1 celula = 5 px): por coluna de celulas,
    a primeira e a ultima celula escura. Engrossa 3 px antes de reduzir (tracos finos nao somem)."""
    h, w = tinta.shape
    W5 = -(-w // CELULA) * CELULA
    H5 = -(-h // CELULA) * CELULA
    m = np.zeros((H5, W5), dtype=bool)
    m[:h, :w] = tinta
    m = ndimage.binary_dilation(m, structure=np.ones((7, 7), dtype=bool))
    # reduz 5x pela media (cinza: 0 = tinta, 255 = branco)
    cel = m.reshape(H5 // CELULA, CELULA, W5 // CELULA, CELULA).mean(axis=(1, 3))
    escuro = (255.0 * (1.0 - cel)) < LIMIAR
    nc = escuro.shape[1]
    topo = [-1] * nc
    base = [-1] * nc
    tem = escuro.any(axis=0)
    primeiros = escuro.argmax(axis=0)
    ultimos = escuro.shape[0] - 1 - escuro[::-1, :].argmax(axis=0)
    for x in range(nc):
        if tem[x]:
            topo[x] = int(primeiros[x])
            base[x] = int(ultimos[x])
    return topo, base


def preparar_molde(caminho, nome, tol, deitar, icc_destino, pasta_tmp, indice):
    """Abre o JPEG, tira o branco de fora (varinha magica nas bordas), recorta e le o formato."""
    img, cor = _abrir(caminho, icc_destino, deitar)
    rgb = np.asarray(img, dtype=np.uint8)
    h, w = rgb.shape[:2]
    cinza = (0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2])
    tinta_doc = cinza < LIMIAR
    if not tinta_doc.any():
        raise ValueError("n\u00e3o encontrei contorno escuro (imagem em branco?)")
    topo_d, base_d = perfil_de_tinta(tinta_doc)
    nc = len(topo_d)
    del tinta_doc, cinza

    pontos = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1),
              (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)]
    fundo = np.zeros((h, w), dtype=bool)
    usados = 0
    rotulos_cache = {}
    for (px, py) in pontos:
        c = min(nc - 1, px // CELULA)
        r = py // CELULA
        if topo_d[c] >= 0 and topo_d[c] - 1 <= r <= base_d[c] + 1:
            continue      # ponto em cima da peca
        if fundo[py, px]:
            usados += 1
            continue
        semente = tuple(int(v) for v in rgb[py, px])
        if semente not in rotulos_cache:
            parecido = np.ones((h, w), dtype=bool)
            for k in range(3):
                canal = rgb[:, :, k].astype(np.int16)
                parecido &= np.abs(canal - semente[k]) <= tol
            rot, _ = ndimage.label(parecido)
            rotulos_cache[semente] = rot
            del parecido
        rot = rotulos_cache[semente]
        lab = rot[py, px]
        if lab > 0:
            fundo |= (rot == lab)
        usados += 1
    rotulos_cache.clear()
    aviso = ""
    if usados == 0 or not fundo.any():
        aviso = "n\u00e3o achei branco nas bordas; a pe\u00e7a foi importada com o fundo"
    peca = ~fundo
    del fundo
    # recorta o transparente
    linhas = np.where(peca.any(axis=1))[0]
    colunas = np.where(peca.any(axis=0))[0]
    if len(linhas) == 0:
        raise ValueError("a pe\u00e7a ficou vazia depois de tirar o branco (toler\u00e2ncia alta demais?)")
    t, b = int(linhas[0]), int(linhas[-1]) + 1
    l, r = int(colunas[0]), int(colunas[-1]) + 1
    peca = peca[t:b, l:r]
    rgba = np.empty((b - t, r - l, 4), dtype=np.uint8)
    rgba[:, :, :3] = rgb[t:b, l:r]
    rgba[:, :, 3] = peca.astype(np.uint8) * 255
    del rgb
    topo, base = perfil_de_tinta(peca)

    m = Molde()
    m.nome = nome
    m.arquivo = caminho
    m.hpx, m.lpx = peca.shape
    m.topo = topo
    m.base = base
    m.aviso = aviso
    m.cor = cor
    m.caminho_rgba = os.path.join(pasta_tmp, "molde_%04d.npy" % indice)
    np.save(m.caminho_rgba, rgba)
    return m
