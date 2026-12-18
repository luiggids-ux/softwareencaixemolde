# -*- coding: utf-8 -*-
"""Tela do programa (tkinter): grade, lista de JPEG, opcoes, previa e salvamento."""
import json
import os
import queue
import threading
import time
import traceback

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from . import calculo, nomes, processo

TOTAL_CONFIRMAR = 500
TITULO = "Programa de encaixe de moldes"


def pasta_config():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    p = os.path.join(base, "Programa de encaixe")
    try:
        os.makedirs(p, exist_ok=True)
    except OSError:
        pass
    return p


ARQ_CFG = os.path.join(pasta_config(), "config.json")


def ler_cfg():
    try:
        with open(ARQ_CFG, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def gravar_cfg(c):
    try:
        with open(ARQ_CFG, "w", encoding="utf-8") as f:
            json.dump(c, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def numero(txt, padrao):
    try:
        n = float(str(txt).replace(",", ".").strip())
        return n if n > 0 else padrao
    except ValueError:
        return padrao


def eh_jpeg(n):
    return n.lower().endswith((".jpg", ".jpeg", ".jpe"))


class MoldeLista(object):
    def __init__(self, arquivo, nome, tam, por, fixa, girar, deitar):
        self.arquivo = arquivo
        self.nome = nome
        self.tam = tam
        self.por = por
        self.fixa = fixa
        self.girar = girar
        self.deitar = deitar


class Trabalho(object):
    """Roda uma funcao em outra linha de execucao e avisa a tela pela fila."""

    def __init__(self, raiz, titulo, funcao, ao_terminar):
        self.raiz = raiz
        self.fila = queue.Queue()
        self.parar = False
        self.ao_terminar = ao_terminar
        self.win = tk.Toplevel(raiz)
        self.win.title(titulo)
        self.win.transient(raiz)
        self.win.resizable(False, False)
        self.win.protocol("WM_DELETE_WINDOW", self.cancelar)
        f = ttk.Frame(self.win, padding=16)
        f.pack(fill="both", expand=True)
        self.txt = ttk.Label(f, text="Preparando...", width=70)
        self.txt.pack(anchor="w")
        self.barra = ttk.Progressbar(f, length=480, maximum=100)
        self.barra.pack(pady=8)
        self.bt = ttk.Button(f, text="Cancelar", command=self.cancelar)
        self.bt.pack()
        self.win.grab_set()

        def rodar():
            try:
                r = funcao(lambda t, p: self.fila.put(("msg", t, p)), lambda: self.parar)
                self.fila.put(("fim", r, None))
            except calculo.Cancelado:
                self.fila.put(("cancelado", None, None))
            except BaseException as e:
                self.fila.put(("erro", e, traceback.format_exc()))

        threading.Thread(target=rodar, daemon=True).start()
        self.raiz.after(100, self.olhar)

    def cancelar(self):
        self.parar = True
        self.txt.config(text="Cancelando...")

    def olhar(self):
        try:
            while True:
                tipo, a, b = self.fila.get_nowait()
                if tipo == "msg":
                    self.txt.config(text=a[:90])
                    if b is not None:
                        self.barra["value"] = b
                else:
                    try:
                        self.win.grab_release()
                    except tk.TclError:
                        pass
                    self.win.destroy()
                    self.ao_terminar(tipo, a, b)
                    return
        except queue.Empty:
            pass
        self.raiz.after(100, self.olhar)


class Aplicativo(object):
    def __init__(self, raiz):
        self.raiz = raiz
        self.cfg = ler_cfg()
        self.moldes = []
        self.giram = set(self.cfg.get("giram", []))
        self.deitam = set(self.cfg.get("deitam", []))
        raiz.title(TITULO + " " + processo.VERSAO)
        try:
            raiz.state("zoomed")
        except tk.TclError:
            raiz.geometry("1280x760")
        self.montar()
        self.redesenhar()

    # ------------------------------------------------------------ tela
    def montar(self):
        r = self.raiz
        rodape = ttk.Frame(r, padding=(10, 0, 10, 10))
        rodape.pack(side="bottom", fill="x")
        ttk.Button(rodape, text="Calcular encaixe", command=self.calcular).pack(ipadx=20, ipady=4)
        principal = ttk.Frame(r, padding=(10, 10, 10, 4))
        principal.pack(fill="both", expand=True)

        # 1. grade
        pg = ttk.LabelFrame(principal, text="1. Grade do pedido (quantidade por tamanho; 16 = PP). Vazia = cada JPEG entra 1 vez.",
                            padding=8)
        pg.pack(fill="x")
        lin = ttk.Frame(pg)
        lin.pack(anchor="w")
        self.campos = {}
        vc = (r.register(lambda s: s == "" or s.isdigit()), "%P")
        for i, t in enumerate(nomes.TAMANHOS):
            ttk.Label(lin, text=t).grid(row=0, column=i)
            v = tk.StringVar()
            e = ttk.Entry(lin, textvariable=v, width=4, justify="center", validate="key", validatecommand=vc)
            e.grid(row=1, column=i, padx=1)
            v.trace_add("write", lambda *a: self.redesenhar())
            self.campos[t] = v
        gb = ttk.Frame(pg)
        gb.pack(fill="x", pady=(6, 0))
        ttk.Button(gb, text="Zerar grade", command=self.zerar).pack(side="left")
        self.lbl_total = ttk.Label(gb, text="")
        self.lbl_total.pack(side="left", padx=10)

        # 2. pecas
        pl = ttk.LabelFrame(principal, text="2. Pe\u00e7as (JPEG) - o tamanho \u00e9 lido no nome do arquivo", padding=8)
        pl.pack(fill="both", expand=True, pady=6)
        fa = ttk.Frame(pl)
        fa.pack(fill="both", expand=True)
        cols = ("tam", "por", "qtd", "girar", "deitar")
        self.lista = ttk.Treeview(fa, columns=cols, show="tree headings", selectmode="extended", height=7)
        self.lista.heading("#0", text="Arquivo")
        self.lista.column("#0", width=380)
        for c, t, w in (("tam", "Tamanho", 70), ("por", "Vezes por pe\u00e7a", 100), ("qtd", "Quantidade", 110),
                        ("girar", "Girar 180\u00b0", 80), ("deitar", "Deitar 90\u00b0", 80)):
            self.lista.heading(c, text=t)
            self.lista.column(c, width=w, anchor="center")
        sb = ttk.Scrollbar(fa, orient="vertical", command=self.lista.yview)
        self.lista.configure(yscrollcommand=sb.set)
        self.lista.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.lista.bind("<<TreeviewSelect>>", self.ao_selecionar)

        ga = ttk.Frame(pl)
        ga.pack(fill="x", pady=(6, 0))
        ttk.Button(ga, text="Adicionar arquivos...", command=self.add_arquivos).pack(side="left")
        ttk.Button(ga, text="Adicionar pasta (com subpastas)...", command=self.add_pasta).pack(side="left", padx=4)
        ttk.Button(ga, text="Colar caminho...", command=self.colar_caminho).pack(side="left")
        ttk.Button(ga, text="Remover selecionados", command=self.remover).pack(side="left", padx=4)
        ttk.Button(ga, text="Limpar lista", command=self.limpar).pack(side="left")

        ge = ttk.Frame(pl)
        ge.pack(fill="x", pady=(6, 0))
        ttk.Label(ge, text="Selecionados:  Tam.").pack(side="left")
        self.ed_tam = tk.StringVar()
        ttk.Entry(ge, textvariable=self.ed_tam, width=5).pack(side="left", padx=(2, 8))
        ttk.Label(ge, text="Vezes por pe\u00e7a").pack(side="left")
        self.ed_por = tk.StringVar()
        ttk.Entry(ge, textvariable=self.ed_por, width=4).pack(side="left", padx=(2, 8))
        ttk.Label(ge, text="Quantidade manual").pack(side="left")
        self.ed_fixa = tk.StringVar()
        ttk.Entry(ge, textvariable=self.ed_fixa, width=5).pack(side="left", padx=(2, 8))
        ttk.Button(ge, text="Aplicar", command=self.aplicar).pack(side="left")
        ttk.Label(ge, text="(v\u00e1rios selecionados: s\u00f3 muda o que estiver preenchido)").pack(side="left", padx=6)

        ttk.Label(pl, text="Quantidade = grade \u00d7 Vezes por pe\u00e7a (ex.: 10 camisas M \u00d7 MANGA M com 2 = 20). "
                           "Quantidade manual preenchida: entra exatamente esse n\u00famero e a grade \u00e9 ignorada.",
                  wraplength=1000).pack(anchor="w", pady=(4, 0))
        gg = ttk.Frame(pl)
        gg.pack(fill="x", pady=(4, 0))
        ttk.Button(gg, text="Girar 180\u00b0 nos selecionados", command=lambda: self.def_giro(True)).pack(side="left")
        ttk.Button(gg, text="N\u00e3o girar nos selecionados", command=lambda: self.def_giro(False)).pack(side="left", padx=4)
        ttk.Button(gg, text="N\u00e3o girar em nenhum", command=lambda: self.def_giro(False, todos=True)).pack(side="left")
        ttk.Label(gg, text="   ").pack(side="left")
        ttk.Button(gg, text="Deitar 90\u00b0 nos selecionados", command=lambda: self.def_deitar(True)).pack(side="left")
        ttk.Button(gg, text="N\u00e3o deitar nos selecionados", command=lambda: self.def_deitar(False)).pack(side="left", padx=4)
        ttk.Button(gg, text="N\u00e3o deitar em nenhum", command=lambda: self.def_deitar(False, todos=True)).pack(side="left")
        self.lbl_aviso = ttk.Label(pl, text="", foreground="#a00")
        self.lbl_aviso.pack(anchor="w", pady=(4, 0))

        # 3 e 4 lado a lado
        baixo = ttk.Frame(principal)
        baixo.pack(fill="x")
        po = ttk.LabelFrame(baixo, text="3. Arquivo do encaixe", padding=8)
        po.pack(side="left", fill="both", expand=True)
        c = self.cfg
        self.v_larg = tk.StringVar(value=c.get("largura", "150"))
        self.v_nome = tk.StringVar(value=c.get("nome", "ENCAIXE"))
        self.v_comp = tk.StringVar(value=c.get("comprimento", "300"))
        self.v_saida = tk.StringVar(value=c.get("pastaSaida", ""))
        self.v_esp = tk.StringVar(value=c.get("distancia", "4"))
        self.v_tol = tk.StringVar(value=c.get("tolerancia", "32"))
        self.v_pri = tk.StringVar()
        self.v_par = tk.BooleanVar(value=c.get("parMangas", True))
        self.v_vaos = tk.BooleanVar(value=c.get("vaos", True))
        linha = ttk.Frame(po)
        linha.pack(anchor="w")
        ttk.Label(linha, text="Largura do tecido (cm):").pack(side="left")
        ttk.Entry(linha, textvariable=self.v_larg, width=7).pack(side="left", padx=(2, 10))
        ttk.Label(linha, text="Nome:").pack(side="left")
        ttk.Entry(linha, textvariable=self.v_nome, width=18).pack(side="left", padx=2)
        linha = ttk.Frame(po)
        linha.pack(anchor="w", pady=4)
        ttk.Label(linha, text="Comprimento m\u00e1ximo (cm):").pack(side="left")
        ttk.Entry(linha, textvariable=self.v_comp, width=7).pack(side="left", padx=2)
        ttk.Label(linha, text="(at\u00e9 %d cm; passou, vai para outro arquivo)" % processo.comp_max_cm()).pack(side="left")
        linha = ttk.Frame(po)
        linha.pack(fill="x")
        ttk.Label(linha, text="Pasta de sa\u00edda:").pack(side="left")
        ttk.Entry(linha, textvariable=self.v_saida, width=40).pack(side="left", padx=2, fill="x", expand=True)
        ttk.Button(linha, text="Escolher...", command=self.escolher_saida).pack(side="left")

        pc = ttk.LabelFrame(baixo, text="4. Como encaixar", padding=8)
        pc.pack(side="left", fill="both", expand=True, padx=(8, 0))
        linha = ttk.Frame(pc)
        linha.pack(anchor="w")
        ttk.Label(linha, text="Espa\u00e7o entre as pe\u00e7as (mm):").pack(side="left")
        ttk.Entry(linha, textvariable=self.v_esp, width=5).pack(side="left", padx=(2, 10))
        ttk.Label(linha, text="Toler\u00e2ncia do branco:").pack(side="left")
        ttk.Entry(linha, textvariable=self.v_tol, width=5).pack(side="left", padx=2)
        linha = ttk.Frame(pc)
        linha.pack(anchor="w", pady=4)
        ttk.Label(linha, text="Prioridade:").pack(side="left")
        self.opcoes_pri = ["Menor comprimento poss\u00edvel",
                           "Organizado por pe\u00e7a (mais uniforme)"]
        cb = ttk.Combobox(linha, textvariable=self.v_pri, values=self.opcoes_pri, state="readonly", width=34)
        cb.pack(side="left", padx=2)
        self.v_pri.set(self.opcoes_pri[1 if c.get("prioridade") == "organizado" else 0])
        ttk.Checkbutton(pc, text="Par de mangas: DIR em p\u00e9 + ESQ girada 180\u00b0, lado a lado",
                        variable=self.v_par).pack(anchor="w")
        ttk.Checkbutton(pc, text="Encaixar pe\u00e7as nos v\u00e3os das outras",
                        variable=self.v_vaos).pack(anchor="w")
        ttk.Label(pc, text="As fileiras come\u00e7am na DIREITA (a sobra fica do lado esquerdo).").pack(anchor="w")


    # ------------------------------------------------------------ grade e lista
    def grade(self):
        g = {}
        for t, v in self.campos.items():
            try:
                g[t] = max(0, int(v.get()))
            except ValueError:
                g[t] = 0
        return g

    def qtd_de(self, m, g=None):
        if m.fixa is not None:
            return m.fixa
        g = g if g is not None else self.grade()
        if not any(g.values()) or m.tam == "":
            return 1
        return g.get(m.tam, 0) * m.por

    def redesenhar(self):
        if not hasattr(self, "lista"):
            return
        sel = set(self.lista.selection())
        self.lista.delete(*self.lista.get_children())
        g = self.grade()
        vazia = not any(g.values())
        total = sem_tam = zerados = 0
        for i, m in enumerate(self.moldes):
            q = self.qtd_de(m, g)
            total += q
            if not vazia and m.tam == "" and m.fixa is None:
                sem_tam += 1
            if q == 0:
                zerados += 1
            iid = str(i)
            self.lista.insert("", "end", iid=iid, text=os.path.basename(m.arquivo),
                              values=(m.tam or "?", "-" if m.fixa is not None else m.por,
                                      str(q) + (" (manual)" if m.fixa is not None else ""),
                                      "Sim" if m.girar else "-", "Sim" if m.deitar else "-"))
            if iid in sel:
                self.lista.selection_add(iid)
        self.lbl_total.config(text="Grade: %d unidade(s)  |  %d JPEG  |  %d pe\u00e7a(s) no encaixe" % (
            sum(g.values()), len(self.moldes), total))
        av = []
        if sem_tam:
            av.append("%d arquivo(s) sem tamanho no nome (\"?\") entram 1 vez: informe o tamanho ou a Quantidade manual" % sem_tam)
        if zerados:
            av.append("%d arquivo(s) com quantidade 0 (n\u00e3o entram)" % zerados)
        self.lbl_aviso.config(text="  |  ".join(av))

    def adicionar(self, caminhos):
        ja = set(os.path.normcase(os.path.abspath(m.arquivo)) for m in self.moldes)
        n = 0
        for f in caminhos:
            if not eh_jpeg(f):
                continue
            k = os.path.normcase(os.path.abspath(f))
            if k in ja:
                continue
            ja.add(k)
            nome = os.path.splitext(os.path.basename(f))[0]
            d = nomes.detectar(nome)
            bg = nomes.base_giro(nome)
            self.moldes.append(MoldeLista(f, nome, d["tam"], d["por"], 1 if d["personal"] else None,
                                          bg in self.giram, bg in self.deitam))
            n += 1
        self.moldes.sort(key=lambda m: (nomes.ordem_tam(m.tam), m.nome.lower()))
        self.redesenhar()
        return n

    def add_arquivos(self):
        fs = filedialog.askopenfilenames(title="Escolha os JPEG das pe\u00e7as",
                                         filetypes=[("JPEG", "*.jpg *.jpeg *.jpe"), ("Todos", "*.*")],
                                         initialdir=self.pasta_inicial())
        if fs:
            self.cfg["ultimaPasta"] = os.path.dirname(fs[0])
            self.adicionar(list(fs))

    def pasta_inicial(self):
        p = self.cfg.get("ultimaPasta") or ""
        try:
            return p if p and os.path.isdir(p) else None
        except OSError:
            return None

    def jpegs_da_pasta(self, p):
        lst = []
        for raiz, _, arqs in os.walk(p):
            for a in arqs:
                if eh_jpeg(a):
                    lst.append(os.path.join(raiz, a))
        return sorted(lst)

    def colar_caminho(self):
        """Pasta ou JPEG digitado/colado (ex.: Z:\\PEDIDOS\\123 ou \\\\servidor\\pasta), sem a janela do Windows."""
        d = tk.Toplevel(self.raiz)
        d.title("Colar caminho")
        d.transient(self.raiz)
        f = ttk.Frame(d, padding=12)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Cole o caminho de uma pasta (as subpastas entram tamb\u00e9m) ou de um JPEG.\n"
                          "Pode colar v\u00e1rios, um por linha. Ex.: Z:\\PEDIDOS\\123  ou  \\\\servidor\\pasta").pack(anchor="w")
        txt = tk.Text(f, width=80, height=6)
        txt.pack(fill="both", expand=True, pady=6)
        txt.focus_set()

        def ok():
            linhas = [l.strip().strip('"').strip() for l in txt.get("1.0", "end").splitlines()]
            linhas = [l for l in linhas if l]
            d.destroy()
            lst, erros = [], []
            for l in linhas:
                try:
                    if os.path.isdir(l):
                        lst.extend(self.jpegs_da_pasta(l))
                        self.cfg["ultimaPasta"] = l
                    elif os.path.isfile(l):
                        lst.append(l)
                    else:
                        erros.append(l)
                except OSError:
                    erros.append(l)
            n = self.adicionar(lst)
            msg = "%d JPEG novo(s) adicionado(s)." % n
            if erros:
                msg += "\n\nN\u00e3o encontrei (confira se o caminho abre no Explorador de Arquivos):\n" + "\n".join(erros)
            messagebox.showinfo(TITULO, msg)

        b = ttk.Frame(f)
        b.pack()
        ttk.Button(b, text="Adicionar", command=ok).pack(side="left", padx=4)
        ttk.Button(b, text="Cancelar", command=d.destroy).pack(side="left")
        d.grab_set()

    def add_pasta(self):
        total = 0
        pastas = 0
        while True:
            p = filedialog.askdirectory(title="Escolha a pasta com os JPEG (as subpastas entram tamb\u00e9m)",
                                        initialdir=self.pasta_inicial())
            if not p:
                break
            self.cfg["ultimaPasta"] = os.path.dirname(p)
            n = self.adicionar(self.jpegs_da_pasta(p))
            total += n
            pastas += 1
            if not messagebox.askyesno(TITULO, "%s: %d JPEG novo(s) adicionado(s).\n\nQuer adicionar outra pasta?" % (
                    os.path.basename(p), n)):
                break
        if pastas and total == 0:
            messagebox.showinfo(TITULO, "Nenhum JPEG novo foi encontrado nessa(s) pasta(s).")

    def selecionados(self):
        return [self.moldes[int(i)] for i in self.lista.selection()]

    def ao_selecionar(self, _ev=None):
        s = self.selecionados()
        if len(s) == 1:
            self.ed_tam.set(s[0].tam)
            self.ed_por.set(str(s[0].por))
            self.ed_fixa.set("" if s[0].fixa is None else str(s[0].fixa))
        elif len(s) > 1:
            self.ed_tam.set("")
            self.ed_por.set("")
            self.ed_fixa.set("")

    def aplicar(self):
        s = self.selecionados()
        if not s:
            messagebox.showinfo(TITULO, "Selecione um ou mais arquivos na lista.")
            return
        tam = nomes.tam_padrao(self.ed_tam.get())
        try:
            por = int(self.ed_por.get())
        except ValueError:
            por = 0
        fx = self.ed_fixa.get().strip()
        fixa = None
        if fx != "":
            try:
                fixa = int(fx)
                if fixa < 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning(TITULO, "Quantidade manual inv\u00e1lida.")
                return
        um = len(s) == 1
        for m in s:
            if tam != "" or um:
                m.tam = tam
            if por > 0:
                m.por = por
            if fixa is not None or um:
                m.fixa = fixa
        self.redesenhar()

    def def_giro(self, girar, todos=False):
        s = self.moldes if todos else self.selecionados()
        if not s:
            messagebox.showinfo(TITULO, "Selecione um ou mais arquivos na lista.")
            return
        for m in s:
            m.girar = girar
            (self.giram.add if girar else self.giram.discard)(nomes.base_giro(m.nome))
        self.redesenhar()

    def def_deitar(self, deitar, todos=False):
        s = self.moldes if todos else self.selecionados()
        if not s:
            messagebox.showinfo(TITULO, "Selecione um ou mais arquivos na lista.")
            return
        for m in s:
            m.deitar = deitar
            (self.deitam.add if deitar else self.deitam.discard)(nomes.base_giro(m.nome))
        self.redesenhar()

    def remover(self):
        idx = set(int(i) for i in self.lista.selection())
        self.moldes = [m for i, m in enumerate(self.moldes) if i not in idx]
        self.lista.selection_set(())
        self.redesenhar()

    def limpar(self):
        self.moldes = []
        self.lista.selection_set(())
        self.redesenhar()

    def zerar(self):
        for v in self.campos.values():
            v.set("")

    def escolher_saida(self):
        p = filedialog.askdirectory(title="Pasta de sa\u00edda (onde ficam os TIFF e o relat\u00f3rio)",
                                    initialdir=self.v_saida.get() if os.path.isdir(self.v_saida.get()) else None)
        if p:
            self.v_saida.set(os.path.normpath(p))

    # ------------------------------------------------------------ calcular
    def opcoes(self):
        op = processo.Opcoes()
        op.largura_cm = numero(self.v_larg.get(), 150)
        op.comprimento_cm = numero(self.v_comp.get(), 300)
        op.espaco_mm = numero(self.v_esp.get(), 4)
        try:
            op.tolerancia = int(self.v_tol.get())
            if not 0 <= op.tolerancia <= 255:
                raise ValueError
        except ValueError:
            op.tolerancia = 32
        op.vaos = bool(self.v_vaos.get())
        op.par_mangas = bool(self.v_par.get())
        op.minimo = self.v_pri.get() != self.opcoes_pri[1]
        op.nome = processo.limpar_nome(self.v_nome.get())
        op.pasta_saida = self.v_saida.get()
        return op

    def salvar_cfg(self, op):
        c = self.cfg
        c["giram"] = sorted(self.giram)
        c["deitam"] = sorted(self.deitam)
        c["largura"] = self.v_larg.get()
        c["nome"] = op.nome
        c["comprimento"] = self.v_comp.get()
        c["distancia"] = self.v_esp.get()
        c["tolerancia"] = str(op.tolerancia)
        c["vaos"] = op.vaos
        c["parMangas"] = op.par_mangas
        c["prioridade"] = "minimo" if op.minimo else "organizado"
        c["pastaSaida"] = op.pasta_saida
        gravar_cfg(c)

    def calcular(self):
        if not self.moldes:
            messagebox.showinfo(TITULO, "Adicione os JPEG das pe\u00e7as.")
            return
        g = self.grade()
        total = sum(self.qtd_de(m, g) for m in self.moldes)
        if total == 0:
            messagebox.showinfo(TITULO, "Nenhuma pe\u00e7a para encaixar: confira a grade e as quantidades.")
            return
        comp = numero(self.v_comp.get(), 0)
        cmax = processo.comp_max_cm()
        if not (0 < comp <= cmax):
            messagebox.showwarning(TITULO, "Comprimento m\u00e1ximo inv\u00e1lido: use de 1 a %d cm." % cmax)
            return
        if not self.v_saida.get() or not os.path.isdir(self.v_saida.get()):
            messagebox.showwarning(TITULO, "Escolha a pasta de sa\u00edda (painel 3). Os TIFF e o relat\u00f3rio s\u00e3o salvos nela.")
            return
        if total > TOTAL_CONFIRMAR and not messagebox.askyesno(
                TITULO, "O encaixe vai ter %d pe\u00e7as. Confere com a grade?\n\nSim = calcular  |  N\u00e3o = voltar e conferir" % total):
            return
        op = self.opcoes()
        self.salvar_cfg(op)
        itens = [processo.Item(m.arquivo, m.nome, m.tam, self.qtd_de(m, g), m.girar, m.deitar) for m in self.moldes]

        def fim(tipo, r, det):
            if tipo == "fim":
                JanelaPrevia(self.raiz, r)
            elif tipo == "erro":
                messagebox.showerror(TITULO, "Erro ao calcular:\n%s\n\n%s" % (r, det[-1500:]))

        Trabalho(self.raiz, "Calculando o encaixe", lambda prog, canc: processo.calcular(itens, op, prog, canc), fim)


class JanelaPrevia(object):
    def __init__(self, raiz, res):
        self.raiz = raiz
        self.res = res
        self.salvos = []
        self.win = tk.Toplevel(raiz)
        self.win.title("Pr\u00e9via do encaixe")
        try:
            self.win.state("zoomed")
        except tk.TclError:
            self.win.geometry("1100x800")
        self.win.protocol("WM_DELETE_WINDOW", self.fechar)
        self.indice = 0
        self.zoom = 1.0
        self.imagens = {}

        topo = ttk.Frame(self.win, padding=8)
        topo.pack(fill="x")
        self.bt_ant = ttk.Button(topo, text="< Anterior", command=lambda: self.ir(-1))
        self.bt_ant.pack(side="left")
        self.lbl = ttk.Label(topo, text="", font=("Segoe UI", 11, "bold"))
        self.lbl.pack(side="left", padx=10)
        self.bt_prox = ttk.Button(topo, text="Pr\u00f3ximo >", command=lambda: self.ir(1))
        self.bt_prox.pack(side="left")
        ttk.Button(topo, text="Menos zoom", command=lambda: self.mudar_zoom(1 / 1.5)).pack(side="left", padx=(20, 2))
        ttk.Button(topo, text="Mais zoom", command=lambda: self.mudar_zoom(1.5)).pack(side="left")
        ttk.Button(topo, text="Fechar", command=self.fechar).pack(side="right")
        self.bt_salvar = ttk.Button(topo, text="Salvar TIFF e relat\u00f3rio", command=self.salvar)
        self.bt_salvar.pack(side="right", padx=6)

        meio = ttk.Frame(self.win)
        meio.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(meio, background="#777")
        sy = ttk.Scrollbar(meio, orient="vertical", command=self.canvas.yview)
        sx = ttk.Scrollbar(meio, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        texto = tk.Text(meio, width=60, wrap="word")
        texto.pack(side="right", fill="y")
        sy.pack(side="right", fill="y")
        sx.pack(side="bottom", fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 120), "units"))
        self.texto = texto
        self.mostrar_relatorio()
        self.win.after(50, self.desenhar)

    def mostrar_relatorio(self, extra=None):
        nomes_arq = self.salvos or ["Encaixe %d" % (i + 1) for i in range(len(self.res.rolos))]
        L = (extra or []) + processo.relatorio(self.res, nomes_arq)
        self.texto.config(state="normal")
        self.texto.delete("1.0", "end")
        self.texto.insert("1.0", "\n".join(L))
        self.texto.config(state="disabled")

    def ir(self, d):
        n = len(self.res.rolos)
        if n:
            self.indice = (self.indice + d) % n
            self.desenhar()

    def mudar_zoom(self, f):
        self.zoom = max(0.2, min(8.0, self.zoom * f))
        self.desenhar()

    def desenhar(self):
        self.canvas.delete("all")
        n = len(self.res.rolos)
        if n == 0:
            self.lbl.config(text="Nenhuma pe\u00e7a entrou no encaixe")
            self.bt_salvar.state(["disabled"])
            return
        rolo = self.res.rolos[self.indice]
        self.lbl.config(text="Encaixe %d de %d  -  %d pe\u00e7as  -  %s cm" % (
            self.indice + 1, n, len(rolo.itens), ("%.1f" % calculo.cm(rolo.ext)).replace(".", ",")))
        if self.indice not in self.imagens:
            self.imagens[self.indice] = processo.previa(self.res, self.indice, escala=10)
        img = self.imagens[self.indice]
        alt_tela = max(200, self.canvas.winfo_height() - 20)
        base = alt_tela / float(img.height)
        z = base * self.zoom
        w = max(1, int(img.width * z))
        h = max(1, int(img.height * z))
        im = img.resize((w, h), Image.Resampling.BILINEAR if z < 1 else Image.Resampling.NEAREST)
        self.foto = ImageTk.PhotoImage(im)
        self.canvas.create_image(10, 10, image=self.foto, anchor="nw")
        self.canvas.create_rectangle(9, 9, 10 + w, 10 + h, outline="#000")
        self.canvas.configure(scrollregion=(0, 0, w + 20, h + 20))

    def salvar(self):
        res = self.res
        pasta = res.opcoes.pasta_saida
        if not os.path.isdir(pasta):
            messagebox.showwarning(TITULO, "A pasta de sa\u00edda n\u00e3o existe mais: " + pasta, parent=self.win)
            return
        nomes_arq = []
        for i in range(len(res.rolos)):
            nomes_arq.append(processo.nome_livre(pasta, res.opcoes.nome, ".tif", nomes_arq))

        def tarefa(prog, canc):
            t0 = time.time()
            feitos = []
            for i, nm in enumerate(nomes_arq):
                caminho = os.path.join(pasta, nm + ".tif")

                def p(t, pct, i=i):
                    prog("Encaixe %d de %d - %s" % (i + 1, len(nomes_arq), t),
                         int((100 * i + pct) / len(nomes_arq)))

                processo.salvar_tiff(res, i, caminho, p, canc)
                feitos.append(caminho)
            rel = processo.salvar_relatorio(res, pasta, nomes_arq, time.time() - t0)
            return feitos, rel

        def fim(tipo, r, det):
            if tipo == "fim":
                feitos, rel = r
                self.salvos = nomes_arq
                self.mostrar_relatorio(["Salvo em: " + pasta] + ["  " + os.path.basename(f) for f in feitos] +
                                       ["Relat\u00f3rio: " + os.path.basename(rel), ""])
                messagebox.showinfo(TITULO, "Pronto! %d arquivo(s) TIFF e o relat\u00f3rio foram salvos em:\n%s" % (
                    len(feitos), pasta), parent=self.win)
            elif tipo == "cancelado":
                messagebox.showinfo(TITULO, "Salvamento cancelado. O arquivo que estava sendo salvo foi descartado.",
                                    parent=self.win)
            elif tipo == "erro":
                messagebox.showerror(TITULO, "Erro ao salvar:\n%s\n\n%s" % (r, det[-1500:]), parent=self.win)

        Trabalho(self.win, "Salvando o encaixe", tarefa, fim)

    def fechar(self):
        self.res.limpar()
        self.win.destroy()


def iniciar():
    raiz = tk.Tk()
    try:
        ttk.Style(raiz).theme_use("vista")
    except tk.TclError:
        pass
    Aplicativo(raiz)
    raiz.mainloop()
