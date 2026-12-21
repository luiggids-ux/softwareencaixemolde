# -*- coding: utf-8 -*-
"""Junta tudo: prepara os JPEG, calcula o encaixe, monta a previa, salva os TIFF e o relatorio."""
import datetime
import os
import re
import shutil
import tempfile
import time

import numpy as np
from PIL import Image

from . import calculo, existente, imagem, nomes, perfil_cor
from .calculo import CELULA, DPI, LIMITE_PX

DA_DIREITA = True          # o encaixe comeca encostado na DIREITA e vai para a esquerda
VERSAO = "1.7.1"


class Opcoes(object):
    def __init__(self):
        self.largura_cm = 150.0
        self.comprimento_cm = 300.0
        self.espaco_mm = 4.0
        self.tolerancia = 32
        self.vaos = True
        self.par_mangas = True
        self.minimo = True
        self.nome = "ENCAIXE"
        self.pasta_saida = ""
        self.bases = []           # encaixes ja salvos para continuar (TIFF ou JPEG)
        self.separar_mm = 1.0     # branco minimo entre pecas soltas do mesmo arquivo para separar


class Item(object):
    """Um JPEG da lista com a quantidade ja calculada."""

    def __init__(self, arquivo, nome, tam, q, girar, deitar, separar=False):
        self.separar = separar
        self.arquivo = arquivo
        self.nome = nome
        self.tam = tam
        self.q = q
        self.girar = girar
        self.deitar = deitar


def comp_max_cm():
    return int(LIMITE_PX / DPI * 2.54)


def aplicar_par_mangas(itens):
    """DIR em pe e ESQ girada, quando existem as duas do mesmo molde e tamanho."""
    tem = set()
    for it in itens:
        d = nomes.detectar(it.nome)
        if d["lado"]:
            tem.add(d["grupo"] + ":" + d["lado"])
    for it in itens:
        d = nomes.detectar(it.nome)
        if d["lado"] and (d["grupo"] + ":D") in tem and (d["grupo"] + ":E") in tem:
            it.girar = (d["lado"] == "E")


class Resultado(object):
    def __init__(self):
        self.rolos = []
        self.falhas = []
        self.moldes = {}
        self.problemas = []
        self.fora_fila = []
        self.larguraPx = 0
        self.W = 0
        self.t_importar = 0.0
        self.t_calcular = 0.0
        self.perfil_origem = ""
        self.itens = []
        self.opcoes = None
        self.pasta_tmp = ""
        self.novos = None          # uid das pecas novas (quando foram adicionadas a um encaixe ja calculado)
        self.anteriores = []       # itens dos calculos anteriores (adicionar pecas)

    def limpar(self):
        if self.pasta_tmp and os.path.isdir(self.pasta_tmp):
            shutil.rmtree(self.pasta_tmp, ignore_errors=True)


def calcular(itens, op, progresso=None, cancelado=None, anterior=None):
    """Prepara os moldes e calcula o encaixe. progresso(texto, pct). cancelado() -> True para parar.
    anterior: um Resultado ja calculado; as pecas novas entram nos espacos em branco dos encaixes dele
    (do primeiro ao ultimo), sem mexer no que ja esta, e o que sobrar vai para arquivos novos."""
    def mostrar(txt, pct):
        if cancelado and cancelado():
            raise calculo.Cancelado()
        if progresso:
            progresso(txt, pct)

    res = Resultado()
    res.itens = itens
    if anterior is not None:
        # mesma largura, espaco, vaos e nome do encaixe ja calculado
        a = anterior.opcoes
        op.largura_cm, op.espaco_mm, op.vaos, op.nome, op.bases = a.largura_cm, a.espaco_mm, a.vaos, a.nome, []
        res.moldes = dict(anterior.moldes)
        res.anteriores = anterior.anteriores + anterior.itens
        res.problemas = list(anterior.problemas)
        res.fora_fila = list(anterior.fora_fila)
    res.opcoes = op
    res.pasta_tmp = anterior.pasta_tmp if anterior is not None else tempfile.mkdtemp(prefix="filamaker_")
    icc, origem = perfil_cor.carregar_perfil()
    res.icc = icc
    res.perfil_origem = origem
    if op.par_mangas:
        aplicar_par_mangas(itens)
    inicio = time.time()
    try:
        fol = calculo.tabela_folga(op.espaco_mm / 25.4 * DPI)
        maxRows = int(min(round(op.comprimento_cm / 2.54 * DPI), LIMITE_PX) // CELULA)
        res.larguraPx = int(round(op.largura_cm / 2.54 * DPI))
        inicial = None
        if op.bases:
            # continuar: a largura vem do encaixe salvo
            docs = []
            for nb, cam in enumerate(op.bases):
                mostrar("Lendo o que j\u00e1 est\u00e1 em " + os.path.basename(cam), 1)
                ex = existente.EncaixeExistente(cam)
                if ex.dpi and abs(ex.dpi - DPI) > 0.5:
                    raise ValueError("%s est\u00e1 em %d DPI; o encaixe precisa estar em %d DPI." % (
                        os.path.basename(cam), round(ex.dpi), DPI))
                if docs and ex.largura != docs[0].largura:
                    raise ValueError("Os encaixes para continuar precisam ter a mesma largura (%s tem %d px, %s tem %d px)." % (
                        docs[0].nome, docs[0].largura, ex.nome, ex.largura))
                ex.ler_formato(lambda pct, nb=nb, cam=cam: mostrar(
                    "Lendo o que j\u00e1 est\u00e1 em %s (%d de %d): %d%%" % (os.path.basename(cam), nb + 1, len(op.bases), pct), 1))
                docs.append(ex)
            res.larguraPx = docs[0].largura
        if anterior is not None:
            res.larguraPx = anterior.larguraPx
        res.W = W = res.larguraPx // CELULA
        if anterior is not None:
            inicial = [r.clonar() for r in anterior.rolos]
        if op.bases:
            fol0 = calculo.tabela_folga(op.espaco_mm / 25.4 * DPI)
            inicial = [ex.rolo(fol0, W, not op.vaos, DA_DIREITA) for ex in docs]

        pecas = []
        n = len(itens)
        for i, it in enumerate(itens):
            if it.q <= 0:
                res.fora_fila.append(it.nome)
                continue
            mostrar("Lendo " + it.nome + " (" + str(i + 1) + " de " + str(n) + ")", 2 + int(48 * i / max(1, n)))
            try:
                ms = imagem.preparar_molde(it.arquivo, it.nome, op.tolerancia, it.deitar, icc, res.pasta_tmp,
                                           len(res.moldes) + i + 1000 * len(res.anteriores), separar=it.separar, dist_mm=op.separar_mm)
            except calculo.Cancelado:
                raise
            except MemoryError:
                res.problemas.append(it.nome + ": sem mem\u00f3ria para abrir este JPEG")
                continue
            except Exception as e:
                res.problemas.append(it.nome + ": " + str(e))
                continue
            if not isinstance(ms, list):
                ms = [ms]
            if ms[0].aviso:
                res.problemas.append(it.nome + ": " + ms[0].aviso)
            d = nomes.detectar(it.nome)
            for m in ms:
                base_chave = it.nome if m.parte is None else "%s #%d" % (it.nome, m.parte[0])
                chave_m = base_chave
                k = 2
                while chave_m in res.moldes:
                    chave_m = "%s (%d)" % (base_chave, k)
                    k += 1
                res.moldes[chave_m] = m
                forma = calculo.Forma(m.topo, m.base)
                if it.girar:
                    forma = calculo.girar_forma(forma)
                if DA_DIREITA:
                    forma = calculo.espelhar_forma(forma)
                forma.girada = bool(it.girar)
                forma.nome = it.nome
                forma.chave = it.nome if m.parte is None else base_chave
                forma.grupo = d["grupo"]
                forma.lado = d["lado"]
                forma.ordTam = nomes.ordem_tam(it.tam)
                forma.lpx = m.lpx
                forma.hpx = m.hpx
                forma.molde = chave_m
                forma.parte = m.parte
                for _ in range(it.q):
                    pecas.append(forma.copia())
        res.t_importar = time.time() - inicio

        t0 = time.time()
        ultimo = [0.0]

        def aviso(k, tot, tent=None):
            agora = time.time()
            if agora - ultimo[0] < 0.3:
                return
            ultimo[0] = agora
            mostrar("Calculando o encaixe" + ((" (tentativa %d de 3)" % tent) if tent else "") +
                    ": pe\u00e7a %d de %d..." % (min(k + 1, tot), tot), 50 + int(45 * k / max(1, tot)))

        r = calculo.empacotar_encaixe(pecas, W, fol, maxRows, aviso, inicial, op.vaos, op.minimo)
        res.rolos = r["rolos"]
        res.falhas = r["falhas"]
        res.t_calcular = time.time() - t0
        if anterior is not None:
            res.novos = set(p.uid for p in pecas)
            res.t_importar += anterior.t_importar
            res.t_calcular += anterior.t_calcular
        cont = {}
        for p in res.falhas:
            cont[p.nome] = cont.get(p.nome, 0) + 1
        for k, v in cont.items():
            res.problemas.append(k + ": %d c\u00f3pia(s) n\u00e3o entraram (maior que a largura ou que o comprimento m\u00e1ximo)" % v)
        mostrar("Pronto", 100)
        return res
    except BaseException:
        if anterior is None:
            res.limpar()
        raise


def posicoes(res, rolo):
    """(peca, x_px, y_px) de cada peca no arquivo final (ja desfeito o espelho do calculo)."""
    out = []
    for (p, x, y) in rolo.itens:
        dx = dy = 0
        if p.girada:
            # a caixa de celulas pode ser um pouco maior que a camada: alinha pelo outro lado
            dx = p.pw * CELULA - p.lpx
            dy = p.ph * CELULA - p.hpx
        xr = (res.W - x - p.pw) if DA_DIREITA else x
        out.append((p, xr * CELULA + dx, y * CELULA + dy))
    return out


def previa(res, indice, escala=10):
    """Imagem reduzida (1 px = escala px do arquivo) do encaixe numero "indice"."""
    rolo = res.rolos[indice]
    larg = max(1, res.larguraPx // escala)
    alt = max(1, rolo.ext * CELULA // escala)
    img = Image.new("RGB", (larg, alt), (255, 255, 255))
    if rolo.doc is not None and rolo.doc.miniatura is not None:
        mi = rolo.doc.miniatura
        if escala != 10:
            mi = mi.resize((max(1, mi.width * 10 // escala), max(1, mi.height * 10 // escala)))
        img.paste(mi, (0, 0))
    peq = {}
    for (p, x, y) in posicoes(res, rolo):
        chave = (p.molde, p.girada)
        if chave not in peq:
            m = res.moldes[p.molde]
            a = np.asarray(m.pixels())
            if p.girada:
                a = a[::-1, ::-1]
            im = Image.fromarray(np.ascontiguousarray(a), "RGBA")
            w = max(1, im.width // escala)
            h = max(1, im.height // escala)
            peq[chave] = im.resize((w, h), Image.Resampling.BOX)
        im = peq[chave]
        img.paste(im, (x // escala, y // escala), im)
    return img


def salvar_tiff(res, indice, caminho, progresso=None, cancelado=None):
    """Monta o encaixe em tamanho real (200 DPI) em faixas, sem carregar tudo na memoria, e grava em TIFF."""
    import tifffile
    rolo = res.rolos[indice]
    largura = res.larguraPx
    altura = max(1, rolo.ext * CELULA)
    T = 256
    larg_t = -(-largura // T) * T
    itens = sorted(posicoes(res, rolo), key=lambda t: t[2])
    cache = {}

    def pix(p):
        chave = (p.molde, p.girada)
        a = cache.get(chave)
        if a is None:
            a = res.moldes[p.molde].pixels()
            if p.girada:
                a = a[::-1, ::-1]
            cache[chave] = a
        return a

    nfaixas = -(-altura // T)
    base_it = rolo.doc.faixas_de(T) if rolo.doc is not None else None

    def faixas():
        ini = 0
        for fy in range(nfaixas):
            if cancelado and cancelado():
                raise calculo.Cancelado()
            if progresso and fy % 8 == 0:
                progresso("Salvando " + os.path.basename(caminho) + ": %d%%" % int(100 * fy / nfaixas),
                          int(100 * fy / nfaixas))
            y0 = fy * T
            y1 = y0 + T
            faixa = np.full((T, larg_t, 3), 255, dtype=np.uint8)
            if base_it is not None:
                try:
                    by, bf = next(base_it)
                    hh = min(bf.shape[0], T)
                    faixa[:hh, :min(bf.shape[1], larg_t)] = bf[:hh, :larg_t]
                except StopIteration:
                    pass
            while ini < len(itens) and itens[ini][2] + itens[ini][0].hpx <= y0:
                ini += 1
            for k in range(ini, len(itens)):
                p, x, y = itens[k]
                if y >= y1:
                    break
                if y + p.hpx <= y0:
                    continue
                a = pix(p)
                sy0 = max(0, y0 - y)
                sy1 = min(p.hpx, y1 - y)
                sx1 = min(p.lpx, largura - x)
                if sx1 <= 0 or sy1 <= sy0:
                    continue
                pedaco = np.asarray(a[sy0:sy1, :sx1])
                masc = pedaco[:, :, 3] > 127
                alvo = faixa[y + sy0 - y0:y + sy1 - y0, x:x + sx1]
                alvo[masc] = pedaco[:, :, :3][masc]
            for tx in range(0, larg_t, T):
                yield faixa[:, tx:tx + T]

    tmp = caminho + ".parcial"
    try:
        _gravar(tifffile, tmp, faixas(), altura, largura, T, res.icc)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    if os.path.exists(caminho):
        os.remove(caminho)
    os.replace(tmp, caminho)
    return caminho


def _gravar(tifffile, tmp, dados, altura, largura, T, icc):
    with tifffile.TiffWriter(tmp, bigtiff=(largura * altura * 3 > 3_900_000_000)) as tw:
        tw.write(dados, shape=(altura, largura, 3), dtype=np.uint8, tile=(T, T),
                 photometric="rgb", compression="zlib", compressionargs={"level": 6},
                 resolution=(DPI, DPI), resolutionunit="INCH", iccprofile=icc, maxworkers=4,
                 software="FilaMaker " + VERSAO)


def nomes_para_salvar(res, pasta):
    """Encaixe continuado: "<nome do arquivo> continuado"; encaixe novo: "<Nome> 01", "02"..."""
    usados = []
    for rolo in res.rolos:
        if rolo.doc is not None:
            base = rolo.doc.nome + " continuado"
            nm = base
            n = 2
            while nm in usados or os.path.exists(os.path.join(pasta, nm + ".tif")):
                nm = "%s %d" % (base, n)
                n += 1
        else:
            nm = nome_livre(pasta, res.opcoes.nome, ".tif", usados)
        usados.append(nm)
    return usados


def nome_livre(pasta, base, ext, usados=()):
    n = 1
    while n < 1000:
        nome = "%s %02d" % (base, n)
        if nome not in usados and not os.path.exists(os.path.join(pasta, nome + ext)):
            return nome
        n += 1
    return base


def limpar_nome(t):
    return re.sub(r'[\\/:\*\?"<>\|]', "_", t).strip() or "ENCAIXE"


def tempo_txt(seg):
    seg = int(round(seg))
    if seg < 60:
        return "%d s" % seg
    return "%d min %02d s" % (seg // 60, seg % 60)


def relatorio(res, nomes_arquivos, t_salvar=0.0):
    L = []
    total_cm = 0.0
    for i, rolo in enumerate(res.rolos):
        giradas = sum(1 for (p, _, _) in rolo.itens if p.girada)
        novas = sum(1 for (p, _, _) in rolo.itens if p.uid in res.novos) if res.novos is not None else 0
        c = calculo.cm(rolo.ext)
        total_cm += c
        nome = nomes_arquivos[i] if i < len(nomes_arquivos) else ("Encaixe %d" % (i + 1))
        if rolo.doc is not None:
            nome += " (continua\u00e7\u00e3o de " + rolo.doc.nome + ", s\u00f3 as pe\u00e7as novas)"
        L.append("%s: +%d pe\u00e7a(s)%s%s, %s cm de comprimento" % (
            nome, len(rolo.itens), (" (%d adicionada(s) agora)" % novas) if res.novos is not None else "",
            (" (%d girada(s) 180\u00b0)" % giradas) if giradas else "", ("%.1f" % c).replace(".", ",")))
        cont = {}
        ordem = {}
        partes = {}
        for (p, _, _) in rolo.itens:
            cont[p.nome] = cont.get(p.nome, 0) + 1
            ordem[p.nome] = p.ordTam
            pt = getattr(p, "parte", None)
            if pt:
                partes[p.nome] = pt[1]
        for nm in sorted(cont, key=lambda k: (ordem[k], k)):
            if nm in partes:
                L.append("     %d  %s  (pe\u00e7as soltas do arquivo, que tem %d)" % (cont[nm], nm, partes[nm]))
            else:
                L.append("     %d  %s" % (cont[nm], nm))
    L.append("Total da fila: %s cm (%s m)" % (("%.1f" % total_cm).replace(".", ","),
                                               ("%.2f" % (round(total_cm) / 100.0)).replace(".", ",")))
    L.append("Tempo: ler os JPEG %s, calcular %s%s" % (tempo_txt(res.t_importar), tempo_txt(res.t_calcular),
                                                        (", salvar %s" % tempo_txt(t_salvar)) if t_salvar else ""))
    L.append("Perfil de cor do encaixe: Adobe RGB (1998), " + res.perfil_origem)
    cores = {}
    for m in res.moldes.values():
        if m.cor and m.arquivo not in cores.get(m.cor, []):
            cores.setdefault(m.cor, []).append(m.arquivo)
    for txt, lst in cores.items():
        L.append("Cor: " + txt + " (" + str(len(lst)) + " JPEG)")
    if res.fora_fila:
        L.append("")
        L.append("Quantidade 0 (n\u00e3o entraram): " + ", ".join(res.fora_fila))
    if res.problemas:
        L.append("")
        L.append("ATEN\u00c7\u00c3O:")
        for p in res.problemas:
            L.append(" - " + p)
    L.append("")
    L.append("MOLDES DO PEDIDO (tamanho - quantidade):")
    if res.anteriores:
        for it in res.anteriores:
            L.append(" - %s  |  %s  |  %d%s%s" % (it.nome, it.tam or "?", it.q,
                                                 "  |  deitada 90\u00b0" if it.deitar else "",
                                                 "  |  girada 180\u00b0" if it.girar else ""))
        L.append("PE\u00c7AS ADICIONADAS DEPOIS:")
    for it in res.itens:
        n_partes = sum(1 for m in res.moldes.values() if m.arquivo == it.arquivo and m.parte)
        L.append(" - %s  |  %s  |  %d%s%s%s" % (it.nome, it.tam or "?", it.q,
                                               "  |  deitada 90\u00b0" if it.deitar else "",
                                               "  |  girada 180\u00b0" if it.girar else "",
                                               ("  |  separado em %d pe\u00e7as" % n_partes) if n_partes else ""))
    return L


def carimbo():
    return datetime.datetime.now().strftime("%Y-%m-%d %Hh%M")


def salvar_relatorio(res, pasta, nomes_arquivos, t_salvar=0.0):
    c = carimbo()
    base = limpar_nome((nomes_arquivos[0] if nomes_arquivos else res.opcoes.nome) + " - relatorio " + c)
    caminho = os.path.join(pasta, base + ".txt")
    n = 2
    while os.path.exists(caminho) and n < 100:
        caminho = os.path.join(pasta, "%s (%d).txt" % (base, n))
        n += 1
    linhas = ["Encaixe de moldes - " + c, ""] + relatorio(res, nomes_arquivos, t_salvar)
    with open(caminho, "w", encoding="utf-8", newline="\r\n") as f:
        f.write("\n".join(linhas))
    return caminho
