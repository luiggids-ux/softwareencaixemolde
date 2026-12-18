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
TITULO = "FilaMaker"


def pasta_config():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    p = os.path.join(base, "FilaMaker")
    try:
        os.makedirs(p, exist_ok=True)
    except OSError:
        pass
    return p


ARQ_CFG = os.path.join(pasta_config(), "config.json")


def pasta_recursos():
    """Pasta dos recursos (icone): junto do programa instalado ou na pasta do codigo."""
    import sys
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "recursos")


def ler_cfg():
    antigo = os.path.join(os.path.dirname(pasta_config()), "Programa de encaixe", "config.json")
    for arq in (ARQ_CFG, antigo):
        try:
            with open(arq, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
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
        self.continuando = None      # Resultado ja calculado que vai receber pecas novas
        self.guardado = None         # lista e grade de antes de adicionar pecas
        raiz.title(TITULO + " " + processo.VERSAO + " - encaixe de moldes")
        self.logo = None
        try:
            ico = os.path.join(pasta_recursos(), "filamaker.png")
            img = Image.open(ico)
            self.icone = ImageTk.PhotoImage(img.resize((64, 64), Image.Resampling.LANCZOS))
            raiz.iconphoto(True, self.icone)
            self.logo = ImageTk.PhotoImage(img.resize((36, 36), Image.Resampling.LANCZOS))
        except Exception:
            pass
        try:
            raiz.state("zoomed")
        except tk.TclError:
            raiz.geometry("1280x760")
        self.montar()
        self.redesenhar()

    # ------------------------------------------------------------ tela
    def montar(self):
        r = self.raiz
        est = ttk.Style(r)
        est.configure("Titulo.TLabel", font=("Segoe UI", 16, "bold"), foreground="#1d3557")
        est.configure("Sub.TLabel", foreground="#555")
        est.configure("Passo.TLabelframe.Label", font=("Segoe UI", 10, "bold"), foreground="#1d3557")
        est.configure("Grande.TButton", font=("Segoe UI", 11, "bold"), padding=(24, 8))
        est.configure("Dica.TLabel", foreground="#666")
        est.configure("Aviso.TLabel", foreground="#b00020")

        topo = ttk.Frame(r, padding=(12, 8, 12, 0))
        topo.pack(fill="x")
        if self.logo is not None:
            ttk.Label(topo, image=self.logo).pack(side="left", padx=(0, 8))
        ttk.Label(topo, text="FilaMaker", style="Titulo.TLabel").pack(side="left")
        ttk.Label(topo, text="   encaixe de moldes para a fila de impress\u00e3o  \u00b7  vers\u00e3o " + processo.VERSAO,
                  style="Sub.TLabel").pack(side="left", pady=(6, 0))

        rodape = ttk.Frame(r, padding=(12, 4, 12, 10))
        rodape.pack(side="bottom", fill="x")
        ttk.Button(rodape, text="Calcular encaixe", style="Grande.TButton", command=self.calcular).pack()

        # faixa que aparece quando as pecas novas vao para um encaixe ja calculado
        self.faixa = tk.Frame(r, background="#fff4d6", padx=12, pady=6)
        self.lbl_faixa = tk.Label(self.faixa, text="", background="#fff4d6", foreground="#5a4200",
                                  font=("Segoe UI", 10, "bold"), justify="left")
        self.lbl_faixa.pack(side="left")
        ttk.Button(self.faixa, text="Desistir de adicionar", command=self.desistir_adicionar).pack(side="right")
        ttk.Button(self.faixa, text="Voltar \u00e0 pr\u00e9via", command=self.voltar_previa).pack(side="right", padx=6)

        principal = ttk.Frame(r, padding=(12, 6, 12, 0))
        principal.pack(fill="both", expand=True)
        self.principal = principal

        # 1. grade
        pg = ttk.LabelFrame(principal, text=" 1. Grade do pedido ", style="Passo.TLabelframe", padding=8)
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
        ttk.Button(lin, text="Zerar", command=self.zerar).grid(row=1, column=len(nomes.TAMANHOS), padx=(8, 0))
        self.lbl_total = ttk.Label(pg, text="", style="Dica.TLabel")
        self.lbl_total.pack(anchor="w", pady=(4, 0))

        # 2. pecas: lista a esquerda, ajustes da selecao a direita
        # 3 e 4 ficam sempre visiveis embaixo; a lista (2) e que encolhe se a tela for baixa
        baixo = ttk.Frame(principal)
        baixo.pack(side="bottom", fill="x")
        pl = ttk.LabelFrame(principal, text=" 2. Pe\u00e7as (JPEG) ", style="Passo.TLabelframe", padding=8)
        pl.pack(fill="both", expand=True, pady=6)
        esq = ttk.Frame(pl)
        esq.pack(side="left", fill="both", expand=True)
        ga = ttk.Frame(esq)
        ga.pack(fill="x", pady=(0, 4))
        ttk.Button(ga, text="+ Arquivos...", command=self.add_arquivos).pack(side="left")
        ttk.Button(ga, text="+ Pasta...", command=self.add_pasta).pack(side="left", padx=4)
        ttk.Button(ga, text="+ Colar caminho...", command=self.colar_caminho).pack(side="left")
        ttk.Button(ga, text="Limpar lista", command=self.limpar).pack(side="right")
        ttk.Button(ga, text="Remover selecionados", command=self.remover).pack(side="right", padx=4)
        fa = ttk.Frame(esq)
        fa.pack(fill="both", expand=True)
        cols = ("tam", "por", "qtd", "girar", "deitar")
        self.lista = ttk.Treeview(fa, columns=cols, show="tree headings", selectmode="extended", height=4)
        self.lista.heading("#0", text="Arquivo")
        self.lista.column("#0", width=330)
        for c, t, w in (("tam", "Tam.", 50), ("por", "Vezes por pe\u00e7a", 95), ("qtd", "Quantidade", 100),
                        ("girar", "Girar 180\u00b0", 75), ("deitar", "Deitar 90\u00b0", 75)):
            self.lista.heading(c, text=t)
            self.lista.column(c, width=w, anchor="center")
        self.lista.tag_configure("zero", foreground="#999")
        self.lista.tag_configure("semtam", foreground="#b00020")
        sb = ttk.Scrollbar(fa, orient="vertical", command=self.lista.yview)
        self.lista.configure(yscrollcommand=sb.set)
        self.lista.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.lista.bind("<<TreeviewSelect>>", self.ao_selecionar)
        self.lista.bind("<Button-1>", self.clique_lista, add="+")
        self.lbl_aviso = ttk.Label(esq, text="", style="Aviso.TLabel")
        self.lbl_aviso.pack(anchor="w", pady=(4, 0))

        dirp = ttk.LabelFrame(pl, text=" Ajustar as pe\u00e7as selecionadas ", padding=10)
        dirp.pack(side="left", fill="y", padx=(10, 0))
        self.lbl_sel = ttk.Label(dirp, text="Nenhuma selecionada", style="Dica.TLabel")
        self.lbl_sel.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        self.ed_tam = tk.StringVar()
        self.ed_por = tk.StringVar()
        self.ed_fixa = tk.StringVar()
        for i, (txt, var) in enumerate((("Tamanho:", self.ed_tam), ("Vezes por pe\u00e7a:", self.ed_por),
                                        ("Quantidade manual:", self.ed_fixa))):
            ttk.Label(dirp, text=txt).grid(row=1 + i, column=0, sticky="w", pady=1)
            ttk.Entry(dirp, textvariable=var, width=7).grid(row=1 + i, column=1, sticky="w", pady=1)
        ttk.Button(dirp, text="Aplicar", command=self.aplicar).grid(row=4, column=0, columnspan=2, sticky="ew", pady=(4, 2))
        ttk.Separator(dirp).grid(row=6, column=0, columnspan=2, sticky="ew", pady=6)
        ttk.Label(dirp, text="Posi\u00e7\u00e3o da pe\u00e7a:").grid(row=7, column=0, columnspan=2, sticky="w")
        self.v_gir = tk.BooleanVar()
        self.v_dei = tk.BooleanVar()
        self.ck_gir = ttk.Checkbutton(dirp, text="Girar 180\u00b0 (de ponta-cabe\u00e7a)", variable=self.v_gir,
                                      command=lambda: self.def_giro(self.v_gir.get()))
        self.ck_gir.grid(row=8, column=0, columnspan=2, sticky="w", pady=2)
        self.ck_dei = ttk.Checkbutton(dirp, text="Deitar 90\u00b0 (sentido hor\u00e1rio)", variable=self.v_dei,
                                      command=lambda: self.def_deitar(self.v_dei.get()))
        self.ck_dei.grid(row=9, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Label(dirp, text="(ou clique no Sim / - da lista)", style="Dica.TLabel").grid(
            row=10, column=0, columnspan=2, sticky="w")
        ttk.Button(dirp, text="Tirar giro e deitar de todas", command=self.tirar_todos).grid(
            row=11, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.estado_ajustes()

        po = ttk.LabelFrame(baixo, text=" 3. Arquivo do encaixe ", style="Passo.TLabelframe", padding=8)
        po.pack(side="left", fill="both", expand=True)
        c = self.cfg
        self.v_modo = tk.StringVar(value="novo")
        self.v_larg = tk.StringVar(value=c.get("largura", "150"))
        self.v_nome = tk.StringVar(value=c.get("nome", "ENCAIXE"))
        self.v_comp = tk.StringVar(value=c.get("comprimento", "300"))
        self.v_saida = tk.StringVar(value=c.get("pastaSaida", ""))
        self.v_esp = tk.StringVar(value=c.get("distancia", "4"))
        self.v_tol = tk.StringVar(value=c.get("tolerancia", "32"))
        self.v_pri = tk.StringVar()
        self.v_par = tk.BooleanVar(value=c.get("parMangas", True))
        self.v_vaos = tk.BooleanVar(value=c.get("vaos", True))
        self.bases = []
        ttk.Radiobutton(po, text="Criar encaixe novo", value="novo", variable=self.v_modo,
                        command=self.estado_modo).grid(row=0, column=0, sticky="w")
        linha = ttk.Frame(po)
        linha.grid(row=1, column=0, sticky="w", padx=(22, 0))
        ttk.Label(linha, text="Largura do tecido (cm):").pack(side="left")
        self.ed_larg = ttk.Entry(linha, textvariable=self.v_larg, width=7)
        self.ed_larg.pack(side="left", padx=(2, 10))
        ttk.Label(linha, text="Nome:").pack(side="left")
        self.ed_nome = ttk.Entry(linha, textvariable=self.v_nome, width=16)
        self.ed_nome.pack(side="left", padx=2)
        ttk.Radiobutton(po, text="Continuar encaixe j\u00e1 salvo (preenche os espa\u00e7os em branco)", value="continuar",
                        variable=self.v_modo, command=self.estado_modo).grid(row=2, column=0, sticky="w", pady=(4, 0))
        linha = ttk.Frame(po)
        linha.grid(row=3, column=0, sticky="we", padx=(22, 0))
        self.bt_base = ttk.Button(linha, text="Escolher TIFF/JPEG...", command=self.escolher_bases)
        self.bt_base.pack(side="left")
        self.bt_base2 = ttk.Button(linha, text="Colar caminho...", command=lambda: self.colar_caminho(bases=True))
        self.bt_base2.pack(side="left", padx=4)
        self.lbl_bases = ttk.Label(linha, text="", style="Dica.TLabel", width=40)
        self.lbl_bases.pack(side="left")
        linha = ttk.Frame(po)
        linha.grid(row=4, column=0, sticky="w", pady=(6, 0))
        ttk.Label(linha, text="Comprimento m\u00e1ximo (cm):").pack(side="left")
        ttk.Entry(linha, textvariable=self.v_comp, width=7).pack(side="left", padx=2)
        ttk.Label(linha, text="(at\u00e9 %d cm; passou, vai para outro arquivo)" % processo.comp_max_cm(),
                  style="Dica.TLabel").pack(side="left")
        linha = ttk.Frame(po)
        linha.grid(row=5, column=0, sticky="we", pady=(4, 0))
        ttk.Label(linha, text="Pasta de sa\u00edda:").pack(side="left")
        ttk.Entry(linha, textvariable=self.v_saida, width=38).pack(side="left", padx=2, fill="x", expand=True)
        ttk.Button(linha, text="Escolher...", command=self.escolher_saida).pack(side="left")
        po.columnconfigure(0, weight=1)
        self.estado_modo()

        pc = ttk.LabelFrame(baixo, text=" 4. Como encaixar ", style="Passo.TLabelframe", padding=8)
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
        self.opcoes_pri = ["Menor comprimento poss\u00edvel", "Organizado por pe\u00e7a (mais uniforme)"]
        cb = ttk.Combobox(linha, textvariable=self.v_pri, values=self.opcoes_pri, state="readonly", width=34)
        cb.pack(side="left", padx=2)
        self.v_pri.set(self.opcoes_pri[1 if c.get("prioridade") == "organizado" else 0])
        ttk.Checkbutton(pc, text="Par de mangas: DIR em p\u00e9 + ESQ girada 180\u00b0, lado a lado",
                        variable=self.v_par).pack(anchor="w")
        ttk.Checkbutton(pc, text="Encaixar pe\u00e7as nos v\u00e3os das outras", variable=self.v_vaos).pack(anchor="w")
        ttk.Label(pc, text="As fileiras come\u00e7am na DIREITA (a sobra fica do lado esquerdo).",
                  style="Dica.TLabel").pack(anchor="w")

    # ------------------------------------------------------------ adicionar pecas ao encaixe calculado
    def adicionar_ao_encaixe(self, res):
        self.continuando = res
        self.guardado = (self.moldes, {t: v.get() for t, v in self.campos.items()})
        self.moldes = []
        for v in self.campos.values():
            v.set("")
        tot = sum(calculo.cm(r.ext) for r in res.rolos)
        self.lbl_faixa.config(text="Adicionando pe\u00e7as aos %d encaixe(s) j\u00e1 calculados (%s cm). "
                                   "Coloque s\u00f3 as pe\u00e7as NOVAS na lista e clique em Calcular encaixe:\n"
                                   "elas entram nos espa\u00e7os em branco do encaixe 1, depois do 2..., e o que sobrar vai para um arquivo novo." % (
                                       len(res.rolos), ("%.1f" % tot).replace(".", ",")))
        self.faixa.pack(fill="x", before=self.principal)
        self.redesenhar()

    def _sair_adicionar(self, restaurar):
        self.faixa.pack_forget()
        if restaurar and self.guardado is not None:
            self.moldes, g = self.guardado
            for t, v in g.items():
                self.campos[t].set(v)
        self.guardado = None
        self.continuando = None
        self.redesenhar()

    def voltar_previa(self):
        res = self.continuando
        self._sair_adicionar(True)
        if res is not None:
            JanelaPrevia(self.raiz, res, self)

    def desistir_adicionar(self):
        res = self.continuando
        if res is not None and not messagebox.askyesno(
                TITULO, "Desistir de adicionar pe\u00e7as? O encaixe calculado antes ser\u00e1 descartado (n\u00e3o foi salvo)."):
            return
        if res is not None:
            res.limpar()
        self._sair_adicionar(True)

    def estado_modo(self):
        cont = self.v_modo.get() == "continuar"
        for w in (self.ed_larg, self.ed_nome):
            w.state(["disabled"] if cont else ["!disabled"])
        for w in (self.bt_base, self.bt_base2):
            w.state(["!disabled"] if cont else ["disabled"])
        if not self.bases:
            self.lbl_bases.config(text="(nenhum escolhido)")
        else:
            nm = ", ".join(os.path.basename(b) for b in self.bases)
            self.lbl_bases.config(text=(nm if len(nm) < 60 else nm[:57] + "..."))

    def definir_bases(self, lst):
        ok = [b for b in lst if b.lower().endswith((".tif", ".tiff", ".jpg", ".jpeg", ".jpe"))]
        if ok:
            self.bases = sorted(ok, key=lambda b: os.path.basename(b).upper())
            self.v_modo.set("continuar")
        self.estado_modo()

    def escolher_bases(self):
        fs = filedialog.askopenfilenames(title="Encaixe(s) j\u00e1 salvo(s) para continuar (mesma largura)",
                                         filetypes=[("Encaixe", "*.tif *.tiff *.jpg *.jpeg"), ("Todos", "*.*")],
                                         initialdir=self.v_saida.get() if os.path.isdir(self.v_saida.get()) else None)
        if fs:
            self.definir_bases(list(fs))

    def estado_ajustes(self):
        s = self.selecionados() if hasattr(self, "lista") else []
        n = len(s)
        self.lbl_sel.config(text="Nenhuma selecionada" if n == 0 else ("1 pe\u00e7a selecionada" if n == 1 else
                                                                       "%d pe\u00e7as selecionadas" % n))
        for ck, var, attr in ((self.ck_gir, self.v_gir, "girar"), (self.ck_dei, self.v_dei, "deitar")):
            if n == 0:
                ck.state(["disabled", "!alternate"])
                var.set(False)
                continue
            ck.state(["!disabled"])
            vals = set(getattr(m, attr) for m in s)
            if len(vals) > 1:
                ck.state(["alternate"])
            else:
                ck.state(["!alternate"])
                var.set(vals.pop())

    def clique_lista(self, ev):
        """Clique na coluna Girar/Deitar troca so aquela linha."""
        if self.lista.identify_region(ev.x, ev.y) != "cell":
            return
        col = self.lista.identify_column(ev.x)
        iid = self.lista.identify_row(ev.y)
        if not iid or col not in ("#4", "#5"):
            return
        m = self.moldes[int(iid)]
        if col == "#4":
            self.mudar_giro([m], not m.girar)
        else:
            self.mudar_deitar([m], not m.deitar)
        return "break"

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
            tags = ("zero",) if q == 0 else (("semtam",) if (not vazia and m.tam == "" and m.fixa is None) else ())
            self.lista.insert("", "end", iid=iid, text=os.path.basename(m.arquivo), tags=tags,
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
        self.estado_ajustes()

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

    def colar_caminho(self, bases=False):
        """Pasta ou arquivo digitado/colado (ex.: Z:\\PEDIDOS\\123 ou \\\\servidor\\pasta), sem a janela do Windows.
        bases=True: encaixes ja salvos (TIFF/JPEG) para continuar."""
        d = tk.Toplevel(self.raiz)
        d.title("Colar caminho")
        d.transient(self.raiz)
        f = ttk.Frame(d, padding=12)
        f.pack(fill="both", expand=True)
        if bases:
            ttk.Label(f, text="Cole o caminho do encaixe j\u00e1 salvo (TIFF ou JPEG). Pode colar v\u00e1rios, um por linha,\n"
                              "todos com a mesma largura. Ex.: Z:\\FILA\\ENCAIXE 01.tif").pack(anchor="w")
        else:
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
            if bases:
                for l in linhas:
                    try:
                        (lst if os.path.isfile(l) else erros).append(l)
                    except OSError:
                        erros.append(l)
                self.definir_bases(lst)
                if erros:
                    messagebox.showinfo(TITULO, "N\u00e3o encontrei (confira se o caminho abre no Explorador de Arquivos):\n" + "\n".join(erros))
                return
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
        else:
            self.ed_tam.set("")
            self.ed_por.set("")
            self.ed_fixa.set("")
        self.estado_ajustes()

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

    def mudar_giro(self, lst, girar):
        for m in lst:
            m.girar = girar
            (self.giram.add if girar else self.giram.discard)(nomes.base_giro(m.nome))
        self.redesenhar()

    def mudar_deitar(self, lst, deitar):
        for m in lst:
            m.deitar = deitar
            (self.deitam.add if deitar else self.deitam.discard)(nomes.base_giro(m.nome))
        self.redesenhar()

    def def_giro(self, girar):
        s = self.selecionados()
        if s:
            self.mudar_giro(s, girar)

    def def_deitar(self, deitar):
        s = self.selecionados()
        if s:
            self.mudar_deitar(s, deitar)

    def tirar_todos(self):
        if self.moldes and messagebox.askyesno(TITULO, "Tirar o giro de 180\u00b0 e o deitar 90\u00b0 de todas as pe\u00e7as da lista?"):
            self.mudar_giro(self.moldes, False)
            self.mudar_deitar(self.moldes, False)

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
        op.bases = list(self.bases) if self.v_modo.get() == "continuar" else []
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
        if self.continuando is None and self.v_modo.get() == "continuar" and not self.bases:
            messagebox.showwarning(TITULO, "Escolha o encaixe j\u00e1 salvo (TIFF ou JPEG) que vai ser continuado (painel 3).")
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

        anterior = self.continuando

        def fim(tipo, r, det):
            if tipo == "fim":
                if anterior is not None and self.continuando is anterior:
                    self.faixa.pack_forget()
                    self.continuando = None
                    self.guardado = None
                JanelaPrevia(self.raiz, r, self)
            elif tipo == "erro":
                messagebox.showerror(TITULO, "Erro ao calcular:\n%s\n\n%s" % (r, det[-1500:]))

        Trabalho(self.raiz, "Calculando o encaixe",
                 lambda prog, canc: processo.calcular(itens, op, prog, canc, anterior=anterior), fim)


class JanelaPrevia(object):
    def __init__(self, raiz, res, app=None):
        self.raiz = raiz
        self.res = res
        self.app = app
        self.salvos = []
        self.win = tk.Toplevel(raiz)
        self.win.title("FilaMaker - pr\u00e9via do encaixe")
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
        ttk.Button(topo, text="Zoom \u2212", command=lambda: self.mudar_zoom(1 / 1.5)).pack(side="left", padx=(20, 2))
        ttk.Button(topo, text="Zoom +", command=lambda: self.mudar_zoom(1.5)).pack(side="left")
        ttk.Button(topo, text="Fechar", command=self.fechar).pack(side="right")
        self.bt_salvar = ttk.Button(topo, text="Salvar TIFF", command=self.salvar)
        self.bt_salvar.pack(side="right", padx=6)
        if app is not None:
            ttk.Button(topo, text="+ Adicionar pe\u00e7as", command=self.adicionar).pack(side="right", padx=6)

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
        nomes_arq = processo.nomes_para_salvar(res, pasta)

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

    def adicionar(self):
        """Volta para a tela principal para escolher as pecas novas, sem perder este encaixe."""
        self.win.destroy()
        self.app.adicionar_ao_encaixe(self.res)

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
