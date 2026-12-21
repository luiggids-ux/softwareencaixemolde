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
        self.parte = None          # (n, total) quando o arquivo foi separado em varias pecas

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


def preparar_molde(caminho, nome, tol, deitar, icc_destino, pasta_tmp, indice, separar=False, dist_mm=1.0):
    """Abre o JPEG, tira o branco de fora (varinha magica nas bordas), recorta e le o formato.
    separar=True: cada peca solta do arquivo vira um Molde (devolve lista)."""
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
    if not peca.any():
        raise ValueError("a pe\u00e7a ficou vazia depois de tirar o branco (toler\u00e2ncia alta demais?)")
    grupos = separar_grupos(peca, dist_mm) if separar else [None]
    moldes = []
    for k, caixa in enumerate(grupos):
        if caixa is None:
            masc = peca
        else:
            (t, b, l, r), lab, rotulos, f = caixa
            masc = np.zeros_like(peca)
            sub = rotulos[t // f:-(-b // f), l // f:-(-r // f)] == lab
            sub = np.repeat(np.repeat(sub, f, axis=0), f, axis=1)
            t0, l0 = (t // f) * f, (l // f) * f
            sub = sub[t - t0:t - t0 + (b - t), l - l0:l - l0 + (r - l)]
            masc[t:b, l:r] = peca[t:b, l:r] & sub
        m = _molde(rgb, masc, nome, caminho, aviso, cor, os.path.join(
            pasta_tmp, "molde_%04d%s.npy" % (indice, "" if caixa is None else "_%02d" % k)))
        if caixa is not None:
            m.parte = (k + 1, len(grupos))
        moldes.append(m)
    return moldes if separar else moldes[0]


DIST_SEPARAR_MM = 1.0      # padrao: pecas do mesmo arquivo com pelo menos isso de branco entre elas viram pecas separadas
MIN_PX = 80                # pontinhos menores que isso (sujeira do JPEG) nao viram peca


def separar_grupos(peca, dist_mm=DIST_SEPARAR_MM):
    """Acha as pecas soltas dentro de um arquivo. Pedacos a menos de dist_mm um do outro ficam juntos.
    Devolve [((t, b, l, r), rotulo, rotulos_reduzidos, fator)], de cima para baixo."""
    h, w = peca.shape
    dist_mm = max(1.0, float(dist_mm))
    dist_px = dist_mm / 25.4 * DPI
    # distancias pequenas precisam do tamanho real; arquivos enormes com distancia grande podem ser reduzidos
    f = 1 if (dist_mm < 3 or h * w <= 40_000_000) else 2
    H, W = -(-h // f) * f, -(-w // f) * f
    m = np.zeros((H, W), dtype=bool)
    m[:h, :w] = peca
    red = m.reshape(H // f, f, W // f, f).any(axis=(1, 3)) if f > 1 else m
    del m
    # cada pedaco cresce "raio" para cada lado: juntam os que tem menos de dist_px de branco entre eles
    raio = max(1, int((dist_px - 1) // 2) // f)
    yy, xx = np.mgrid[-raio:raio + 1, -raio:raio + 1]
    disco = (yy * yy + xx * xx) <= raio * raio
    junto = ndimage.binary_dilation(red, structure=disco)
    rotulos, n = ndimage.label(junto)
    rotulos[~red] = 0
    if n <= 1:
        return [None]
    caixas = ndimage.find_objects(rotulos)
    contagem = ndimage.sum(red, rotulos, index=np.arange(1, n + 1))
    out = []
    for lab, cx in enumerate(caixas, start=1):
        if cx is None or contagem[lab - 1] * f * f < MIN_PX:
            continue
        t, b = cx[0].start * f, min(h, cx[0].stop * f)
        l, r = cx[1].start * f, min(w, cx[1].stop * f)
        # aperta a caixa nos pixels de verdade
        sub = peca[t:b, l:r] & np.repeat(np.repeat(rotulos[cx] == lab, f, axis=0), f, axis=1)[:b - t, :r - l]
        ys = np.where(sub.any(axis=1))[0]
        xs = np.where(sub.any(axis=0))[0]
        if len(ys) == 0:
            continue
        out.append(((t + int(ys[0]), t + int(ys[-1]) + 1, l + int(xs[0]), l + int(xs[-1]) + 1), lab, rotulos, f))
    if len(out) <= 1:
        return [None]
    out.sort(key=lambda c: (c[0][0], c[0][2]))
    return out


def _molde(rgb, peca, nome, caminho, aviso, cor, destino):
    """Recorta o transparente em volta, guarda os pixels e le o formato."""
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
    topo, base = perfil_de_tinta(peca)

    m = Molde()
    m.nome = nome
    m.arquivo = caminho
    m.hpx, m.lpx = peca.shape
    m.topo = topo
    m.base = base
    m.aviso = aviso
    m.cor = cor
    m.caminho_rgba = destino
    np.save(m.caminho_rgba, rgba)
    return m
