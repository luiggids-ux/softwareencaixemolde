# -*- coding: utf-8 -*-
"""Calculo do encaixe: o mesmo do script "Encaixe de moldes.jsx", convertido para Python.

Cada peca e descrita, por coluna de celulas, pela primeira e pela ultima celula escura.
Cada coluna do tecido guarda os trechos ja ocupados (com a folga escolhida em volta), entao
pecas menores podem entrar nos vaos que ficam entre as maiores, inclusive nas laterais.
"""
import math

DPI = 200
CELULA = 5                 # 1 celula do encaixe = 5 px (0,635 mm a 200 DPI)
LIMITE_PX = 65000          # limite do JPEG (65535 px por lado), cerca de 825 cm a 200 DPI
PESO_VAO = 4               # cada celula de vao deixado conta como 4 celulas de comprimento
TOL_FILEIRA_CM = 3         # desnivel permitido entre as pecas de uma mesma fileira


def cm(celulas):
    return round(celulas * CELULA / DPI * 2.54 * 10) / 10


class Forma(object):
    """Formato de uma peca (por coluna: primeira e ultima celula ocupada; -1 = coluna vazia)."""
    __slots__ = ("pw", "top", "bot", "maxBot", "ph", "area",
                 "nome", "chave", "grupo", "lado", "ordTam", "girada", "lpx", "hpx", "molde", "uid", "parte")

    def __init__(self, top, bot):
        self.pw = len(top)
        self.top = top
        self.bot = bot
        mb = 0
        area = 0
        for i in range(self.pw):
            if bot[i] > mb:
                mb = bot[i]
            if top[i] >= 0:
                area += bot[i] - top[i] + 1
        self.maxBot = mb
        self.ph = mb + 1
        self.area = area
        self.nome = ""
        self.chave = ""
        self.grupo = "|"
        self.lado = ""
        self.ordTam = 0
        self.girada = False
        self.parte = None
        self.lpx = 0
        self.hpx = 0
        self.molde = None
        self.uid = None

    def copiar_dados(self, outra):
        for k in ("nome", "chave", "grupo", "lado", "ordTam", "girada", "lpx", "hpx", "molde", "parte"):
            setattr(self, k, getattr(outra, k))

    def copia(self):
        """Cada copia e uma peca propria, mas divide o formato com as outras copias."""
        c = Forma.__new__(Forma)
        for k in Forma.__slots__:
            setattr(c, k, getattr(self, k))
        c.uid = None
        return c


def girar_forma(p):
    """A mesma peca girada 180 graus (nunca espelhada, nunca deitada)."""
    H = p.ph - 1
    t, b = [], []
    for c in range(p.pw - 1, -1, -1):
        if p.top[c] < 0:
            t.append(-1)
            b.append(-1)
        else:
            t.append(H - p.bot[c])
            b.append(H - p.top[c])
    f = Forma(t, b)
    f.copiar_dados(p)
    return f


def espelhar_forma(p):
    """So para o CALCULO do encaixe da direita para a esquerda (no fim cada posicao e espelhada de volta)."""
    f = Forma(p.top[::-1], p.bot[::-1])
    f.copiar_dados(p)
    return f


def tabela_folga(espaco_px):
    """Folga em volta de cada peca, igual em todas as direcoes (circulo de raio = espaco).
    fol[d] - 1 = quantas celulas acima e abaixo da peca ficam bloqueadas na coluna "d" colunas ao lado."""
    g = espaco_px / CELULA
    fol = []
    d = 0
    while True:
        dx = max(0, d - 1)
        if d > 0 and dx >= g:
            break
        fol.append(1 + int(math.ceil(math.sqrt(g * g - dx * dx) - 1e-9)))
        d += 1
    return fol


class Rolo(object):
    __slots__ = ("occ", "ext", "itens", "existente", "fechado", "doc")

    def __init__(self, W):
        self.occ = [[] for _ in range(W)]
        self.ext = 0
        self.itens = []          # (peca, x, y)
        self.existente = False
        self.fechado = False
        self.doc = None

    def clonar(self):
        r = Rolo.__new__(Rolo)
        r.occ = [L[:] for L in self.occ]
        r.ext = self.ext
        r.itens = self.itens[:]
        r.existente = self.existente
        r.fechado = self.fechado
        r.doc = self.doc
        return r


def ocupar(L, a, b):
    """Junta o trecho [a, b] na lista ordenada de trechos ocupados da coluna ([a0, b0, a1, b1, ...])."""
    n = []
    i = 0
    ln = len(L)
    while i < ln and L[i + 1] < a - 1:
        i += 2
    n = L[:i]
    while i < ln and L[i] <= b + 1:
        if L[i] < a:
            a = L[i]
        if L[i + 1] > b:
            b = L[i + 1]
        i += 2
    n.append(a)
    n.append(b)
    n.extend(L[i:])
    return n


def primeiro_trecho(L, a):
    """Primeiro trecho (indice par) da lista que termina em "a" ou depois (busca binaria)."""
    lo, hi = 0, len(L) >> 1
    while lo < hi:
        m = (lo + hi) >> 1
        if L[2 * m + 1] < a:
            lo = m + 1
        else:
            hi = m
    return 2 * lo


class Dica(object):
    __slots__ = ("c",)

    def __init__(self):
        self.c = 0


def caber_desde(occ, f, x, y0, teto, dica):
    """Menor y (a partir de y0) em que a forma cabe com a ponta esquerda na coluna x; -1 se passar de "teto"."""
    pw, top, bot = f.pw, f.top, f.bot
    y = y0 if y0 > 0 else 0
    ok = 0
    c = dica.c if dica.c < pw else 0
    if y > teto:
        return -1
    while ok < pw:
        t = top[c]
        if t >= 0:
            L = occ[x + c]
            if L:
                a = y + t
                b = y + bot[c]
                nova = -1
                # primeiro trecho que termina em "a" ou depois
                k = primeiro_trecho(L, a)
                if k < len(L) and L[k] <= b:
                    nova = L[k + 1] + 1 - t
                if nova > y:
                    # desce a peca e confere de novo a mesma coluna
                    y = nova
                    ok = 0
                    dica.c = c
                    if y > teto:
                        return -1
                    continue
        ok += 1
        c += 1
        if c == pw:
            c = 0
    return y


def vao_acima(occ, f, x, y):
    """Quanto vao vazio fica preso acima da peca, em media por coluna (olha 1 coluna a cada 3)."""
    w = 0
    n = 0
    top = f.top
    for c in range(0, f.pw, 3):
        t = top[c]
        if t < 0:
            continue
        n += 1
        a = y + t
        L = occ[x + c]
        if not L:
            continue
        k = primeiro_trecho(L, a)
        if k > 0:
            w += a - (L[k - 1] + 1)
    return (w / n) if n else 0


def melhor_posicao(rolo, f, W, maxRows):
    """Melhor lugar para a peca: onde ela termina mais para cima sem deixar vao preso acima dela."""
    best = [None]
    alt = f.maxBot + 1
    dica = Dica()
    xmax = W - f.pw
    if xmax < 0:
        return None
    teto0 = maxRows - alt
    occ = rolo.occ

    def testar(x):
        teto = teto0
        b = best[0]
        if b is not None:
            lim = int(math.floor(b[2])) - alt
            if lim < teto:
                teto = lim
        y = caber_desde(occ, f, x, 0, teto, dica)
        if y < 0:
            return
        nota = y + alt + PESO_VAO * vao_acima(occ, f, x, y)
        if b is None or nota < b[2] or (nota == b[2] and x < b[0]):
            best[0] = (x, y, nota)

    passo = 8
    for x1 in range(0, xmax + 1, passo):
        testar(x1)
    if xmax % passo != 0:
        testar(xmax)
    if best[0] is not None:
        bx = best[0][0]
        for x2 in range(max(0, bx - passo + 1), min(xmax, bx + passo - 1) + 1):
            testar(x2)
    if best[0] is None:
        return None
    return (best[0][0], best[0][1])


def colocar_no_rolo(rolo, peca, pos, W, fol):
    D = len(fol) - 1
    px, py = pos
    occ = rolo.occ
    fechado = rolo.fechado
    for c in range(peca.pw):
        t = peca.top[c]
        if t < 0:
            continue
        a = py + t
        b = py + peca.bot[c]
        for d in range(-D, D + 1):
            idx = px + c + d
            if idx < 0 or idx >= W:
                continue
            e = fol[-d if d < 0 else d] - 1
            # encaixe "fechado" (sem usar vaos): tudo acima da peca tambem conta como ocupado
            occ[idx] = ocupar(occ[idx], 0 if (fechado or a - e < 0) else a - e, b + e)
    fim = py + peca.maxBot + 1
    if fim > rolo.ext:
        rolo.ext = fim
    rolo.itens.append((peca, px, py))


# ---------------------------------------------------------------------
# FILEIRAS INTERCALADAS
# ---------------------------------------------------------------------

def colocar_sequencia(rolo, seq, ini, W, fol, maxRows, passos):
    """Coloca a sequencia no rolo; devolve quantas pecas couberam (a partir do inicio)."""
    tol = int(round(TOL_FILEIRA_CM / 2.54 * DPI / CELULA))
    fil = None           # [y, x, id]
    dica = Dica()
    i = ini
    n = len(seq)
    while i < n:
        f = seq[i]
        alt = f.maxBot + 1
        feito = None
        if fil is None:
            if f.pw > W or alt > maxRows:
                return 0
            feito = (0, 0)
            fil = [0, 0, ""]
        else:
            y0 = fil[0] - tol
            teto = min(fil[0] + tol, maxRows - alt)
            chave = fil[2] + ">" + f.chave
            xmax = W - f.pw
            fx = fil[1]

            def tentar(x):
                if x <= fx or x > xmax:
                    return None
                y = caber_desde(rolo.occ, f, x, y0, teto, dica)
                return (x, y) if y >= 0 else None

            if chave in passos:
                xp = fx + passos[chave]
                for dx in range(-3, 1):
                    feito = tentar(xp + dx)
                    if feito:
                        break
                if feito:
                    vt = tentar(feito[0] - 1)
                    while vt:
                        feito = vt
                        vt = tentar(feito[0] - 1)
            if not feito:
                passo = 4
                x = fx + 1
                while x <= xmax:
                    r = tentar(x)
                    if r:
                        feito = r
                        for x2 in range(x - 1, x - passo, -1):
                            r2 = tentar(x2)
                            if r2:
                                feito = r2
                        break
                    x += passo
                if feito and fil[0] == feito[1]:
                    passos[chave] = feito[0] - fx
            if not feito:
                return i - ini   # fileira cheia
        colocar_no_rolo(rolo, f, feito, W, fol)
        fil[1] = feito[0]
        fil[2] = f.chave
        i += 1
    return i - ini


class Modelo(object):
    __slots__ = ("n", "slots", "bw", "bh", "chaves")


def fileira_modelo(seq, ini, W, fol, maxRows, passos):
    """Fileira-modelo a partir de seq[ini]: posicoes relativas (topo = 0) das pecas que cabem numa fileira."""
    r = Rolo(W)
    n = colocar_sequencia(r, seq, ini, W, fol, maxRows, passos)
    it = r.itens
    minY = min([y for (_, _, y) in it]) if it else 0
    slots = []
    bw = bh = 0
    for (f, x, y) in it:
        sx, sy = x, y - minY
        if sx + f.pw > bw:
            bw = sx + f.pw
        if sy + f.maxBot + 1 > bh:
            bh = sy + f.maxBot + 1
        slots.append((sx, sy, f))
    m = Modelo()
    m.n = n
    m.slots = slots
    m.bw = bw
    m.bh = bh
    m.chaves = None
    return m


def caber_bloco(rolo, m, bx, maxRows, dica):
    """Menor y em que o bloco inteiro cabe com a esquerda na coluna bx; -1 se nao cabe."""
    by = 0
    mudou = True
    while mudou:
        mudou = False
        if by + m.bh > maxRows:
            return -1
        for (sx, sy, f) in m.slots:
            y = caber_desde(rolo.occ, f, bx + sx, by + sy, maxRows - (f.maxBot + 1), dica)
            if y < 0:
                return -1
            if y - sy > by:
                by = y - sy
                mudou = True
                break
    return by


def colocar_fileira(rolo, seq, ini, m, W, fol, maxRows):
    if m.bw > W:
        return False
    by = caber_bloco(rolo, m, 0, maxRows, Dica())
    if by < 0:
        return False
    for j, (sx, sy, _) in enumerate(m.slots):
        colocar_no_rolo(rolo, seq[ini + j], (sx, by + sy), W, fol)
    return True


def colocar_em_fileiras(rolo, seq, ini, W, fol, maxRows, passos, cache):
    i = ini
    n = len(seq)
    while i < n:
        m = cache.get(seq[i].chave)
        serve = m is not None and m.n <= n - i
        if serve:
            for k in range(m.n):
                if seq[i + k].chave != m.chaves[k]:
                    serve = False
                    break
        if not serve:
            m = fileira_modelo(seq, i, W, fol, maxRows, passos)
            m.chaves = [seq[i + k2].chave for k2 in range(m.n)]
            if m.n < n - i:
                cache[seq[i].chave] = m
        if m.n == 0:
            return i - ini
        if not colocar_fileira(rolo, seq, i, m, W, fol, maxRows):
            return i - ini
        i += m.n
    return i - ini


def sequencia_grupo(g):
    seq = []
    n = max([len(l) for l in g["listas"]] or [0])
    for i in range(n):
        for l in g["listas"]:
            if i < len(l):
                seq.append(l[i])
    return seq


def preencher_vaos(rolos, seq, W, fol, maxRows, passos):
    resto = []
    nao_cabe = set()
    par_nao_cabe = set()
    modelos_par = {}
    i = 0
    while i < len(seq):
        p = seq[i]
        q = seq[i + 1] if i + 1 < len(seq) else None
        if p.lado == "D" and q is not None and q.lado == "E" and q.grupo == p.grupo:
            kp = p.chave + ">" + q.chave
            if kp not in par_nao_cabe:
                m = modelos_par.get(kp)
                if m is None:
                    m = modelos_par[kp] = fileira_modelo([p, q], 0, W, fol, maxRows, passos)
                if m.n == 2 and colocar_bloco_no_vao(rolos, [p, q], m, W, fol):
                    i += 2
                    continue
                par_nao_cabe.add(kp)
        ok = False
        if p.chave not in nao_cabe:
            for r in rolos:
                if r.ext <= 0:
                    continue
                pos = melhor_posicao(r, p, W, r.ext)
                if pos:
                    colocar_no_rolo(r, p, pos, W, fol)
                    ok = True
                    break
            if not ok:
                nao_cabe.add(p.chave)
        if not ok:
            resto.append(p)
        i += 1
    return resto


def colocar_bloco_no_vao(rolos, pecas, m, W, fol):
    """Coloca um bloco (ex.: par de mangas) no vao mais alto de algum encaixe, sem passar do comprimento atual."""
    dica = Dica()
    for rolo in rolos:
        if rolo.ext <= 0:
            continue
        best = None
        for bx in range(0, W - m.bw + 1, 8):
            by = caber_bloco(rolo, m, bx, rolo.ext, dica)
            if by >= 0 and (best is None or by < best[1]):
                best = (bx, by)
        if best:
            for j, (sx, sy, _) in enumerate(m.slots):
                colocar_no_rolo(rolo, pecas[j], (best[0] + sx, best[1] + sy), W, fol)
            return True
    return False


_PROX_UID = [1]


def melhor_encaixe_nos_vaos(rolos, pool, W, fol, maxRows, passos, marcar):
    """Enche os vaos escolhendo sempre a MAIOR peca que cabe, de qualquer tipo/tamanho;
    par DIR + ESQ tenta entrar encaixado."""
    formas = []
    por_chave = {}
    for p in pool:
        f = por_chave.get(p.chave)
        if f is None:
            f = por_chave[p.chave] = {"chave": p.chave, "area": p.area, "lado": p.lado, "grupo": p.grupo,
                                      "pecas": [], "falhou": False}
            formas.append(f)
        f["pecas"].append(p)
    formas.sort(key=lambda a: -a["area"])
    par_falhou = set()
    modelos = {}
    andou = True
    while andou:
        andou = False
        for fo in formas:
            if fo["falhou"] or not fo["pecas"]:
                continue
            pc = fo["pecas"][0]
            if fo["lado"] == "D" and fo["chave"] not in par_falhou:
                par = None
                for f2 in formas:
                    if f2["lado"] == "E" and f2["grupo"] == fo["grupo"] and f2["pecas"]:
                        par = f2
                        break
                if par is not None:
                    q = par["pecas"][0]
                    kk = pc.chave + ">" + q.chave
                    if kk not in modelos:
                        modelos[kk] = fileira_modelo([pc, q], 0, W, fol, maxRows, passos)
                    if modelos[kk].n == 2 and colocar_bloco_no_vao(rolos, [pc, q], modelos[kk], W, fol):
                        fo["pecas"].pop(0)
                        par["pecas"].pop(0)
                        marcar(pc)
                        marcar(q)
                        andou = True
                        break
                par_falhou.add(fo["chave"])
            for r in rolos:
                if r.ext <= 0:
                    continue
                pos = melhor_posicao(r, pc, W, r.ext)
                if pos:
                    colocar_no_rolo(r, pc, pos, W, fol)
                    fo["pecas"].pop(0)
                    marcar(pc)
                    andou = True
                    break
            if andou:
                break
            # o espaco so diminui: se nao coube agora, nao cabe mais nesta rodada
            fo["falhou"] = True


def tipo_da_peca(p):
    g = str(p.grupo)
    return g[:g.rfind("|")]


class Cancelado(Exception):
    pass


def empacotar_encaixe(pecas, W, fol, maxRows, aviso=None, inicial=None, usar_vaos=True, minimo=True):
    """Modo "menor comprimento": monta o encaixe de 3 jeitos (so o calculo) e fica com o mais curto."""
    if not minimo:
        return empacotar_fileiras(pecas, W, fol, maxRows, aviso, inicial, usar_vaos, False, 1)
    melhor = None
    for v in (1, 2, 3):
        ini = None
        if isinstance(inicial, list):
            ini = [r.clonar() for r in inicial]
        elif inicial is not None:
            ini = inicial.clonar()
        av = None
        if aviso:
            av = (lambda vv: (lambda k, t: aviso(k, t, vv)))(v)
        res = empacotar_fileiras(pecas, W, fol, maxRows, av, ini, usar_vaos, True, v)
        res["total"] = sum(r.ext for r in res["rolos"])
        if (melhor is None or len(res["falhas"]) < len(melhor["falhas"]) or
                (len(res["falhas"]) == len(melhor["falhas"]) and (len(res["rolos"]) < len(melhor["rolos"]) or
                 (len(res["rolos"]) == len(melhor["rolos"]) and res["total"] < melhor["total"])))):
            melhor = res
    return melhor


def empacotar_fileiras(pecas, W, fol, maxRows, aviso, inicial, usar_vaos, minimo, variante):
    def novo_rolo_principal():
        r0 = Rolo(W)
        r0.fechado = not usar_vaos
        return r0

    if isinstance(inicial, list):
        rolos = inicial[:] if inicial else [novo_rolo_principal()]
    else:
        rolos = [inicial if inicial is not None else novo_rolo_principal()]
    falhas = []
    passos = {}
    cont = {"feitas": 0}
    total = len(pecas)

    grupos = {}
    lista = []
    maior_area = 0
    for p in pecas:
        if p.area > maior_area:
            maior_area = p.area
        if p.uid is None:
            p.uid = _PROX_UID[0]
            _PROX_UID[0] += 1
        if p.pw > W or p.ph > maxRows:
            falhas.append(p)
            cont["feitas"] += 1
            continue
        g = grupos.get(p.grupo)
        if g is None:
            g = grupos[p.grupo] = {"ordTam": p.ordTam, "tipos": [tipo_da_peca(p)], "area": 0, "pw": 0, "ph": 0,
                                   "dir": [], "esq": [], "outros": [], "removido": False}
            lista.append(g)
        if p.area > g["area"]:
            g["area"] = p.area
        if p.pw > g["pw"]:
            g["pw"] = p.pw
        if p.ph > g["ph"]:
            g["ph"] = p.ph
        if p.lado == "D":
            g["dir"].append(p)
        elif p.lado == "E":
            g["esq"].append(p)
        else:
            g["outros"].append(p)
    for gg in lista:
        gg["par"] = bool(gg["dir"]) and bool(gg["esq"])
        gg["listas"] = [gg["dir"], gg["esq"]] if gg["par"] else [gg["outros"] + gg["dir"] + gg["esq"]]
        if gg["par"] and gg["outros"]:
            gg["listas"].append(gg["outros"])
        gg["pequena"] = gg["area"] < maior_area * 0.12
    # no mesmo tamanho, pecas grandes de medidas parecidas (ex.: FRENTE e COSTAS) vao alternando na mesma fileira
    juntos = []
    for a1 in range(len(lista)):
        ga = lista[a1]
        if ga["removido"]:
            continue
        juntos.append(ga)
        if ga["pequena"] or ga["par"]:
            continue
        for b1 in range(a1 + 1, len(lista)):
            gb = lista[b1]
            if gb["removido"] or gb["pequena"] or gb["par"] or gb["ordTam"] != ga["ordTam"]:
                continue
            if (abs(ga["pw"] - gb["pw"]) <= 0.15 * max(ga["pw"], gb["pw"]) and
                    abs(ga["ph"] - gb["ph"]) <= 0.15 * max(ga["ph"], gb["ph"])):
                ga["listas"] = ga["listas"] + gb["listas"]
                ga["tipos"] = ga["tipos"] + gb["tipos"]
                if gb["area"] > ga["area"]:
                    ga["area"] = gb["area"]
                gb["removido"] = True
    lista = juntos
    area_tipo = {}
    for g in lista:
        for tp in g["tipos"]:
            if tp not in area_tipo or g["area"] > area_tipo[tp]:
                area_tipo[tp] = g["area"]
    for g in lista:
        g["tipos"].sort()
        g["nomeTipo"] = "+".join(g["tipos"])
        g["rank"] = 0
        for tp in g["tipos"]:
            if area_tipo[tp] > g["rank"]:
                g["rank"] = area_tipo[tp]
    rank_nome = {}
    for g in lista:
        nt = g["nomeTipo"]
        if nt not in rank_nome or g["rank"] > rank_nome[nt]:
            rank_nome[nt] = g["rank"]
    lista.sort(key=lambda g: (-rank_nome[g["nomeTipo"]], g["nomeTipo"], g["ordTam"], -g["area"]))

    blocos = []
    k = 0
    while k < len(lista):
        gr = lista[k]
        if gr["pequena"] and usar_vaos:
            blocos.append({"pequena": True, "grupos": [gr]})
            k += 1
            continue
        bl = {"pequena": False, "grupos": [gr]}
        while k + 1 < len(lista) and lista[k + 1]["nomeTipo"] == gr["nomeTipo"] and not (lista[k + 1]["pequena"] and usar_vaos):
            k += 1
            bl["grupos"].append(lista[k])
        blocos.append(bl)
        k += 1
    if variante in (2, 3):
        resto = blocos[1:]
        if variante == 2:
            resto.reverse()
        for b in resto:
            b["grupos"] = b["grupos"][::-1]
        blocos = blocos[:1] + resto

    feito = set()

    def marcar(pc):
        if pc.uid not in feito:
            feito.add(pc.uid)
            cont["feitas"] += 1

    def faltam(lst):
        return [x for x in lst if x.uid not in feito]

    def seq_de(blo):
        o = []
        for g in blo["grupos"]:
            o.extend(sequencia_grupo(g))
        return o

    for kb in range(len(blocos)):
        bloco = blocos[kb]
        if minimo and usar_vaos:
            pool = []
            for kp in range(kb, len(blocos)):
                pool.extend(faltam(seq_de(blocos[kp])))
            melhor_encaixe_nos_vaos(rolos, pool, W, fol, maxRows, passos, marcar)
            if aviso:
                aviso(cont["feitas"], total)
        seq = faltam(seq_de(bloco))
        if not seq:
            continue
        if bloco["pequena"]:
            for pc in seq:
                ok = False
                for r in rolos:
                    pos = melhor_posicao(r, pc, W, maxRows)
                    if pos:
                        colocar_no_rolo(r, pc, pos, W, fol)
                        ok = True
                        break
                if not ok:
                    nr = novo_rolo_principal()
                    pos2 = melhor_posicao(nr, pc, W, maxRows)
                    if pos2:
                        colocar_no_rolo(nr, pc, pos2, W, fol)
                        rolos.append(nr)
                    else:
                        falhas.append(pc)
                marcar(pc)
                if aviso:
                    aviso(cont["feitas"], total)
            continue
        cache = {}
        if usar_vaos and not minimo:
            sobra = preencher_vaos(rolos, seq, W, fol, maxRows, passos)
            for sv in seq:
                marcar(sv)
            seq = sobra
            if aviso:
                aviso(cont["feitas"], total)
        ini = 0
        rr = 0
        while ini < len(seq):
            if rr >= len(rolos):
                rolos.append(novo_rolo_principal())
            n = colocar_em_fileiras(rolos[rr], seq, ini, W, fol, maxRows, passos, cache)
            # so conta como "nao cabe" num encaixe realmente vazio (um encaixe continuado nao tem itens,
            # mas ja esta ocupado: a peca vai para o proximo)
            if n == 0 and not rolos[rr].itens and not rolos[rr].existente:
                falhas.append(seq[ini])
                marcar(seq[ini])
                ini += 1
                continue
            for nm in range(ini, ini + n):
                marcar(seq[nm])
            ini += n
            if aviso:
                aviso(cont["feitas"], total)
            if ini < len(seq):
                rr += 1
    res = [r for r in rolos if r.itens]
    return {"rolos": res, "falhas": falhas}
