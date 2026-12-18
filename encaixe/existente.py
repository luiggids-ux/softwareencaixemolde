# -*- coding: utf-8 -*-
"""Encaixe ja salvo (TIFF ou JPEG) que vai receber mais pecas nos espacos em branco."""
import os

import numpy as np
from PIL import Image

from .calculo import CELULA, DPI, Rolo, ocupar
from .imagem import LIMIAR

Image.MAX_IMAGE_PIXELS = None


def _rgb(a):
    """Qualquer formato (cinza, RGBA, 16 bits...) vira RGB 8 bits."""
    a = np.asarray(a)
    if a.dtype == np.uint16:
        a = (a >> 8).astype(np.uint8)
    elif a.dtype != np.uint8:
        a = np.clip(a, 0, 255).astype(np.uint8)
    if a.ndim == 2:
        a = np.repeat(a[:, :, None], 3, axis=2)
    elif a.shape[2] == 1:
        a = np.repeat(a, 3, axis=2)
    elif a.shape[2] > 3:
        a = a[:, :, :3]
    return a


class EncaixeExistente(object):
    def __init__(self, caminho):
        self.caminho = caminho
        self.nome = os.path.splitext(os.path.basename(caminho))[0]
        self.tiff = caminho.lower().endswith((".tif", ".tiff"))
        self.icc = None
        self.dpi = None
        if self.tiff:
            import tifffile
            with tifffile.TiffFile(caminho) as tf:
                pg = tf.pages[0]
                self.altura, self.largura = int(pg.shape[0]), int(pg.shape[1])
                try:
                    xr = pg.tags["XResolution"].value
                    v = xr[0] / float(xr[1])
                    unid = pg.tags["ResolutionUnit"].value if "ResolutionUnit" in pg.tags else 2
                    self.dpi = v * 2.54 if int(unid) == 3 else v
                except Exception:
                    self.dpi = None
                if 34675 in pg.tags:
                    self.icc = bytes(pg.tags[34675].value)
        else:
            with Image.open(caminho) as im:
                self.largura, self.altura = im.size
                d = im.info.get("dpi")
                self.dpi = float(d[0]) if d else None
                self.icc = im.info.get("icc_profile")
        self.topo = []
        self.base = []
        self.miniatura = None

    def faixas(self):
        """Devolve (y0, faixa RGB) de cima para baixo, sem abrir o arquivo inteiro de uma vez (TIFF)."""
        if self.tiff:
            import tifffile
            with tifffile.TiffFile(self.caminho) as tf:
                pg = tf.pages[0]
                if pg.is_tiled or len(pg.dataoffsets) > 1:
                    atual_y = None
                    faixa = None
                    for dados, idx, forma in pg.segments():
                        y, x = int(idx[2]), int(idx[3])
                        h, w = int(forma[-3]), int(forma[-2])
                        if atual_y is None or y != atual_y:
                            if faixa is not None:
                                yield atual_y, faixa
                            atual_y = y
                            hh = min(h, self.altura - y)
                            faixa = np.full((hh, self.largura, 3), 255, dtype=np.uint8)
                        if dados is None:
                            continue
                        d = _rgb(np.asarray(dados).reshape(tuple(forma[-3:])))
                        hh = min(d.shape[0], faixa.shape[0])
                        ww = min(d.shape[1], self.largura - x)
                        faixa[:hh, x:x + ww] = d[:hh, :ww]
                    if faixa is not None:
                        yield atual_y, faixa
                    return
                a = _rgb(pg.asarray())
            yield 0, a
            return
        with Image.open(self.caminho) as im:
            im = im.convert("RGB")
            a = np.asarray(im)
        passo = 512
        for y in range(0, a.shape[0], passo):
            yield y, a[y:y + passo]

    def faixas_de(self, T):
        """As mesmas faixas, recortadas em blocos de exatamente T linhas (a ultima pode ser menor)."""
        buf = None
        y_buf = 0
        for y0, f in self.faixas():
            buf = f if buf is None else np.concatenate([buf, f], axis=0)
            while buf.shape[0] >= T:
                yield y_buf, buf[:T]
                buf = buf[T:]
                y_buf += T
        if buf is not None and buf.shape[0]:
            yield y_buf, buf

    def ler_formato(self, progresso=None):
        """Por coluna de celulas: a primeira e a ultima celula com tinta. Faz tambem a miniatura da previa."""
        nc = -(-self.largura // CELULA)
        topo = np.full(nc, -1, dtype=np.int64)
        base = np.full(nc, -1, dtype=np.int64)
        mini = []
        lw = nc * CELULA
        for y0, f in self.faixas():
            if progresso:
                progresso(int(100 * y0 / max(1, self.altura)))
            cinza = 0.299 * f[:, :, 0] + 0.587 * f[:, :, 1] + 0.114 * f[:, :, 2]
            esc = cinza < LIMIAR
            if esc.shape[1] < lw:
                esc = np.pad(esc, ((0, 0), (0, lw - esc.shape[1])))
            col = esc.reshape(esc.shape[0], nc, CELULA).any(axis=2)          # linhas x colunas de celulas
            tem = col.any(axis=0)
            if tem.any():
                prim = col.argmax(axis=0) + y0
                ult = col.shape[0] - 1 - col[::-1].argmax(axis=0) + y0
                pc = prim // CELULA
                uc = ult // CELULA
                novo = tem & (topo < 0)
                topo[novo] = pc[novo]
                velho = tem & (topo >= 0)
                topo[velho] = np.minimum(topo[velho], pc[velho])
                base[tem] = np.maximum(base[tem], uc[tem])
            # miniatura: 1 de cada 10 pixels
            ini = (-y0) % 10
            mini.append(f[ini::10, ::10].copy())
        # folga de 1 celula (os tracos finos engrossam um pouco, como no script)
        t2 = topo.copy()
        b2 = base.copy()
        for d in (-1, 1):
            vt = np.roll(topo, d)
            vb = np.roll(base, d)
            if d == 1:
                vt[0] = -1
                vb[0] = -1
            else:
                vt[-1] = -1
                vb[-1] = -1
            ok = vt >= 0
            sem = ok & (t2 < 0)
            t2[sem] = vt[sem]
            com = ok & (t2 >= 0)
            t2[com] = np.minimum(t2[com], vt[com])
            b2[ok] = np.maximum(b2[ok], vb[ok])
        tem = t2 >= 0
        t2[tem] = np.maximum(0, t2[tem] - 1)
        b2[tem] = b2[tem] + 1
        self.topo = [int(v) for v in t2]
        self.base = [int(v) for v in b2]
        self.miniatura = Image.fromarray(np.concatenate(mini, axis=0)) if mini else None
        return self

    def rolo(self, fol, W, fechado, da_direita):
        """O que ja esta no encaixe vira area ocupada (coluna por coluna, do topo ate o fim da tinta)."""
        r = Rolo(W)
        r.existente = True
        r.fechado = fechado
        r.doc = self
        D = len(fol) - 1
        for x in range(min(W, len(self.topo))):
            if self.base[x] < 0:
                continue
            if self.base[x] + 1 > r.ext:
                r.ext = self.base[x] + 1
            xc = (W - 1 - x) if da_direita else x
            for d in range(-D, D + 1):
                idx = xc + d
                if idx < 0 or idx >= W:
                    continue
                e = fol[-d if d < 0 else d] - 1
                r.occ[idx] = ocupar(r.occ[idx], 0 if fechado else max(0, self.topo[x] - e), self.base[x] + e)
        return r
