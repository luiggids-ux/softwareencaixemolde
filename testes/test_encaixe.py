# -*- coding: utf-8 -*-
"""Teste do encaixe com moldes de mentira: nenhuma peca encosta em outra e tudo fica dentro do tecido.
Rodar: python -m pytest testes"""
import os
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from encaixe import calculo, nomes, processo  # noqa: E402


def _cm(v):
    return int(v / 2.54 * 200)


def _molde(pasta, nome, pts, w, h, cor):
    im = Image.new("RGB", (_cm(w) + 40, _cm(h) + 40), "white")
    ImageDraw.Draw(im).polygon([(_cm(x) + 20, _cm(y) + 20) for x, y in pts], fill=cor, outline="black", width=6)
    caminho = os.path.join(pasta, nome + ".jpg")
    im.save(caminho, dpi=(200, 200), quality=92)
    return caminho


def _gerar(pasta):
    for t, s in (("P", 0.94), ("M", 1.0)):
        w, h = 52 * s, 72 * s
        _molde(pasta, "FRENTE " + t, [(0, 8), (w * .3, 0), (w * .4, 6), (w * .6, 6), (w * .7, 0), (w, 8), (w * .95, 25),
                                      (w, h), (0, h), (w * .05, 25)], w, h, (200, 40, 40))
        mw, mh = 40 * s, 25 * s
        tri = [(0, mh), (mw * .1, mh * .3), (mw * .5, 0), (mw * .9, mh * .3), (mw, mh)]
        _molde(pasta, "MANGA DIR " + t, tri, mw, mh, (40, 160, 40))
        _molde(pasta, "MANGA ESQ " + t, tri, mw, mh, (40, 160, 40))
        _molde(pasta, "GOLA " + t, [(0, 0), (42 * s, 0), (42 * s, 6), (0, 6)], 42 * s, 6, (220, 180, 0))


def _rodar(minimo):
    pasta = tempfile.mkdtemp()
    _gerar(pasta)
    grade = {"P": 3, "M": 4}
    itens = []
    for f in sorted(os.listdir(pasta)):
        nome = os.path.splitext(f)[0]
        d = nomes.detectar(nome)
        itens.append(processo.Item(os.path.join(pasta, f), nome, d["tam"], grade[d["tam"]] * d["por"], False, False))
    op = processo.Opcoes()
    op.minimo = minimo
    op.comprimento_cm = 200
    return processo.calcular(itens, op)


def _conferir(res):
    total = sum(len(r.itens) for r in res.rolos)
    assert total == 28 and not res.falhas
    for rolo in res.rolos:
        assert rolo.ext * calculo.CELULA <= round(200 / 2.54 * 200)
        mapa = np.zeros((rolo.ext + 5, res.W), dtype=np.int32)
        for (p, x, y) in rolo.itens:
            assert 0 <= x and x + p.pw <= res.W
            for c in range(p.pw):
                if p.top[c] >= 0:
                    col = mapa[y + p.top[c]:y + p.bot[c] + 1, x + c]
                    assert not col.any(), "pecas sobrepostas"
                    col[:] = 1


def test_menor_comprimento():
    res = _rodar(True)
    try:
        _conferir(res)
        with tempfile.TemporaryDirectory() as d:
            cam = processo.salvar_tiff(res, 0, os.path.join(d, "t.tif"))
            import tifffile
            with tifffile.TiffFile(cam) as tf:
                pg = tf.pages[0]
                assert pg.shape == (res.rolos[0].ext * calculo.CELULA, res.larguraPx, 3)
                assert 34675 in pg.tags   # perfil de cor
    finally:
        res.limpar()


def test_organizado():
    res = _rodar(False)
    try:
        _conferir(res)
    finally:
        res.limpar()


def test_nomes():
    d = nomes.detectar("JOAO - MANGA ESQ 16")
    assert d["tam"] == "PP" and d["lado"] == "E" and d["personal"] and d["grupo"] == "MANGA|PP"
    assert nomes.detectar("MANGA G1")["por"] == 2


def test_continuar_encaixe_salvo():
    """Encaixe salvo em TIFF e em JPEG recebe pecas novas nos vaos, sem encostar no que ja estava."""
    res = _rodar(True)
    try:
        with tempfile.TemporaryDirectory() as d:
            base_tif = processo.salvar_tiff(res, len(res.rolos) - 1, os.path.join(d, "BASE.tif"))
            base_jpg = os.path.join(d, "BASE.jpg")
            Image.open(base_tif).save(base_jpg, quality=90, dpi=(200, 200))
            pasta = tempfile.mkdtemp()
            _gerar(pasta)
            for base in (base_tif, base_jpg):
                itens = [processo.Item(os.path.join(pasta, f), os.path.splitext(f)[0], "P", 2, False, False)
                         for f in sorted(os.listdir(pasta)) if f.startswith("GOLA P")]
                op = processo.Opcoes()
                op.bases = [base]
                op.comprimento_cm = 200
                r2 = processo.calcular(itens, op)
                try:
                    assert r2.rolos[0].doc is not None and len(r2.rolos[0].itens) == 2
                    assert processo.nomes_para_salvar(r2, d)[0] == "BASE continuado"
                    saida = processo.salvar_tiff(r2, 0, os.path.join(d, "cont.tif"))
                    assert Image.open(saida).size[0] == Image.open(base_tif).size[0]
                finally:
                    r2.limpar()
    finally:
        res.limpar()


def test_adicionar_pecas_ao_encaixe_calculado():
    """Pecas novas entram nos vaos dos encaixes ja calculados, sem mexer nas que ja estavam."""
    res = _rodar(True)
    try:
        antes = [[(p.uid, x, y) for (p, x, y) in r.itens] for r in res.rolos]
        pasta = tempfile.mkdtemp()
        _gerar(pasta)
        itens = [processo.Item(os.path.join(pasta, "GOLA M.jpg"), "GOLA M", "M", 6, False, False),
                 processo.Item(os.path.join(pasta, "FRENTE M.jpg"), "FRENTE M", "M", 3, True, False)]
        op = processo.Opcoes()
        op.comprimento_cm = 200
        r2 = processo.calcular(itens, op, anterior=res)
        assert r2.pasta_tmp == res.pasta_tmp
        for i, lst in enumerate(antes):
            depois = [(p.uid, x, y) for (p, x, y) in r2.rolos[i].itens if p.uid not in r2.novos]
            assert depois == lst, "pecas antigas mudaram de lugar"
        assert sum(len(r.itens) for r in r2.rolos) == 28 + 9
        res2 = res
        res = r2
        _conferir_sem_sobrepor(r2)
        assert res2.rolos[0].itens == [(p, x, y) for (p, x, y) in res2.rolos[0].itens]
        rel = "\n".join(processo.relatorio(r2, ["A", "B", "C"]))
        assert "adicionada(s) agora" in rel and "PE\u00c7AS ADICIONADAS DEPOIS" in rel
    finally:
        res.limpar()


def _conferir_sem_sobrepor(res):
    for rolo in res.rolos:
        mapa = np.zeros((rolo.ext + 5, res.W), dtype=np.int32)
        for (p, x, y) in rolo.itens:
            for c in range(p.pw):
                if p.top[c] >= 0:
                    col = mapa[y + p.top[c]:y + p.bot[c] + 1, x + c]
                    assert not col.any(), "pecas sobrepostas"
                    col[:] = 1
