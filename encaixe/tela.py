# -*- coding: utf-8 -*-
"""Tela do FilaMaker (tkinter), no estilo do Edge Print: lista a esquerda, previa com reguas no meio,
configuracoes a direita. O calculo e o mesmo de sempre (processo.py / calculo.py)."""
import json
import os
import queue
import threading
import time
import traceback

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from . import calculo, icones, nomes, processo, tema
from .calculo import DPI as DPI_ARQ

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


def texto_rotacao(girar, deitar):
    """Coluna Rotacao: deitar = 90 graus (horario); deitar + girar = 270 graus."""
    if girar and deitar:
        return "270\u00b0"
    if deitar:
        return "90\u00b0"
    if girar:
        return "180\u00b0"
    return "-"


def eh_jpeg(n):
    return n.lower().endswith((".jpg", ".jpeg", ".jpe"))


class Dica(object):
    """Textinho que aparece com o mouse em cima de um botao."""

    def __init__(self, w, texto):
        self.w, self.texto, self.win = w, texto, None
        w.bind("<Enter>", self.mostrar, add="+")
        w.bind("<Leave>", self.esconder, add="+")
        w.bind("<ButtonPress>", self.esconder, add="+")

    def mostrar(self, _e=None):
        if self.win is not None:
            return
        x = self.w.winfo_rootx() + 4
        y = self.w.winfo_rooty() + self.w.winfo_height() + 4
        self.win = tk.Toplevel(self.w)
        self.win.wm_overrideredirect(True)
        self.win.wm_geometry("+%d+%d" % (x, y))
        tk.Label(self.win, text=self.texto, background="#ffffe0", relief="solid", borderwidth=1,
                 padx=6, pady=2).pack()

    def esconder(self, _e=None):
        if self.win is not None:
            self.win.destroy()
            self.win = None


class MoldeLista(object):
    def __init__(self, arquivo, nome, tam, por, fixa, girar, deitar, separar=False):
        self.separar = separar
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
    """Tela unica: lista a esquerda, previa com reguas no meio e configuracoes a direita."""

    MARGEM = 12        # espaco em volta do tecido na previa (px da tela)
    ESCALA = 10        # a previa e montada com 1 px = 10 px do arquivo (20 DPI)

    def __init__(self, raiz):
        self.raiz = raiz
        self.cfg = ler_cfg()
        self.moldes = []
        self.giram = set(self.cfg.get("giram", []))
        self.deitam = set(self.cfg.get("deitam", []))
        self.separam = set(self.cfg.get("separam", []))
        self.res = None              # encaixe calculado mostrado na previa
        self.salvos = []             # nomes dos arquivos depois de salvar
        self.salvos_rip = None       # nome da impressora quando o "salvar" foi o Enviar para o RIP
        self.zoom = None             # None = ajustar a largura
        self.imagens = {}
        self.fotos = []
        self.limites = []
        self.enviados = []           # arquivos mandados para a pasta quente do RIP: [caminho, pego?]
        self.continuando = None      # Resultado ja calculado que vai receber pecas novas
        self.guardado = None         # lista e grade de antes de adicionar pecas
        raiz.title(TITULO + " " + processo.VERSAO + " - encaixe de moldes")
        raiz.minsize(1200, 700)
        self.logo = None
        try:
            img = Image.open(os.path.join(pasta_recursos(), "filamaker.png"))
            self.icone = ImageTk.PhotoImage(img.resize((64, 64), Image.Resampling.LANCZOS))
            raiz.iconphoto(True, self.icone)
            self.logo = ImageTk.PhotoImage(img.resize((30, 30), Image.Resampling.LANCZOS))
        except Exception:
            pass
        try:
            raiz.state("zoomed")
        except tk.TclError:
            raiz.geometry("1366x768")
        raiz.protocol("WM_DELETE_WINDOW", self.sair)
        self.montar()
        self.redesenhar()
        self.atualizar_barra()
        raiz.after(200, self.desenhar_previa)

    # ------------------------------------------------------------ tela
    def montar(self):
        r = self.raiz
        self.tema_claro = ttk.Style(r).theme_use()
        self.escuro = bool(self.cfg.get("escuro", False))
        self.cor = tema.aplicar(r, self.escuro, self.tema_claro)

        # ---------- barra de ferramentas (como no Edge Print) ----------
        barra = ttk.Frame(r, padding=(8, 6, 8, 6))
        barra.pack(fill="x")
        if self.logo is not None:
            ttk.Label(barra, image=self.logo).pack(side="left", padx=(0, 6))
        ttk.Label(barra, text="FilaMaker", style="Titulo.TLabel").pack(side="left", padx=(0, 14))

        def bt(txt, cmd, estilo="Barra.TButton"):
            b = ttk.Button(barra, text=txt, command=cmd, style=estilo)
            b.pack(side="left", padx=2)
            return b

        def sep():
            ttk.Separator(barra, orient="vertical").pack(side="left", fill="y", padx=8)

        bt("+ Arquivos", self.add_arquivos)
        bt("+ Pasta", self.add_pasta)
        bt("+ Colar caminho", self.colar_caminho)
        sep()
        bt("\u25b6 Calcular encaixe", self.calcular, "Principal.TButton")
        self.bt_add = bt("+ Adicionar pe\u00e7as", self.comecar_adicionar)
        self.bt_salvar = bt("\U0001F4BE Salvar TIFF", self.salvar)
        self.bt_rip = bt("\U0001F5A8 Enviar para o RIP", self.enviar_rip)
        self.bt_limpar = bt("\u2715 Limpar encaixe", self.limpar_encaixe)
        ttk.Label(barra, text="v" + processo.VERSAO, style="Dica.TLabel").pack(side="right")
        ttk.Separator(r).pack(fill="x")

        # faixa que aparece quando as pecas novas vao para um encaixe ja calculado
        self.faixa = tk.Frame(r, padx=12, pady=5)
        self.lbl_faixa = tk.Label(self.faixa, text="",
                                  font=("Segoe UI", 9, "bold"), justify="left")
        self.lbl_faixa.pack(side="left")
        ttk.Button(self.faixa, text="Desistir de adicionar", command=self.desistir_adicionar).pack(side="right")

        # barra de status embaixo
        rod = ttk.Frame(r)
        rod.pack(side="bottom", fill="x")
        self.bt_tema = ttk.Button(rod, text="", command=self.trocar_tema)
        self.bt_tema.pack(side="right", padx=4, pady=1)
        self.status = ttk.Label(rod, text="", relief="sunken", anchor="w", padding=(8, 2))
        self.status.pack(side="left", fill="x", expand=True)

        corpo = ttk.PanedWindow(r, orient="horizontal")
        corpo.pack(fill="both", expand=True)
        self.corpo = corpo
        esq = ttk.Frame(corpo, padding=(8, 6, 4, 6))
        meio = ttk.Frame(corpo, padding=(4, 6, 4, 6))
        dirp = ttk.Frame(corpo, padding=(4, 6, 8, 6))
        corpo.add(esq, weight=0)
        corpo.add(meio, weight=1)
        corpo.add(dirp, weight=0)
        self.montar_esquerda(esq)
        self.montar_meio(meio)
        self.montar_direita(dirp)
        self.pintar()

    def montar_esquerda(self, esq):
        r = self.raiz
        # 1. grade
        pg = ttk.LabelFrame(esq, text=" 1. Grade do pedido ", style="Passo.TLabelframe", padding=6)
        pg.pack(fill="x")
        lin = ttk.Frame(pg)
        lin.pack(anchor="w")
        self.campos = {}
        vc = (r.register(lambda s: s == "" or s.isdigit()), "%P")
        por_linha = 10
        for i, t in enumerate(nomes.TAMANHOS):
            lr, c = divmod(i, por_linha)
            ttk.Label(lin, text=t).grid(row=lr * 2, column=c)
            v = tk.StringVar()
            e = ttk.Entry(lin, textvariable=v, width=4, justify="center", validate="key", validatecommand=vc)
            e.grid(row=lr * 2 + 1, column=c, padx=1, pady=(0, 3))
            v.trace_add("write", lambda *a: self.redesenhar())
            self.campos[t] = v
        gl = ttk.Frame(pg)
        gl.pack(fill="x")
        self.lbl_total = ttk.Label(gl, text="", style="Dica.TLabel")
        self.lbl_total.pack(side="left")
        ttk.Button(gl, text="Zerar", command=self.zerar, width=7).pack(side="right")

        # 2. pecas
        pl = ttk.LabelFrame(esq, text=" 2. Pe\u00e7as (JPEG) ", style="Passo.TLabelframe", padding=6)
        pl.pack(fill="both", expand=True, pady=(6, 0))
        fa = ttk.Frame(pl)
        fa.pack(fill="both", expand=True)
        cols = ("tam", "por", "qtd", "rot")
        self.lista = ttk.Treeview(fa, columns=cols, show="tree headings", selectmode="extended", height=6)
        self.lista.heading("#0", text="Arquivo")
        self.lista.column("#0", width=150, minwidth=80)
        for c, t, w in (("tam", "Tam.", 44), ("por", "Vezes", 52), ("qtd", "Qtd.", 84),
                        ("rot", "Rota\u00e7\u00e3o", 70)):
            self.lista.heading(c, text=t)
            self.lista.column(c, width=w, minwidth=w, anchor="center", stretch=False)
        sb = ttk.Scrollbar(fa, orient="vertical", command=self.lista.yview)
        self.lista.configure(yscrollcommand=sb.set)
        self.lista.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.lista.bind("<<TreeviewSelect>>", self.ao_selecionar)
        self.ativar_arrastar(self.lista)
        self.lista.bind("<Button-1>", self.clique_lista, add="+")
        self.lista.bind("<Delete>", lambda e: self.remover())
        self.lista.bind("<Control-a>", lambda e: (self.lista.selection_set(self.lista.get_children()), "break")[1])
        self.lista.bind("<Control-A>", lambda e: (self.lista.selection_set(self.lista.get_children()), "break")[1])
        gb = ttk.Frame(pl)
        gb.pack(fill="x", pady=(4, 0))
        ttk.Button(gb, text="Limpar lista", command=self.limpar).pack(side="left")
        self.lbl_aviso = ttk.Label(pl, text="", style="Aviso.TLabel", wraplength=380)
        self.lbl_aviso.pack(anchor="w", pady=(2, 0))

        # ajustes da selecao
        aj = ttk.LabelFrame(esq, text=" Ajustar as pe\u00e7as selecionadas ", style="Passo.TLabelframe", padding=6)
        aj.pack(fill="x", pady=(6, 0))
        self.lbl_sel = ttk.Label(aj, text="Nenhuma selecionada", style="Dica.TLabel")
        self.lbl_sel.grid(row=0, column=0, columnspan=6, sticky="w")
        lp = ttk.Frame(aj)
        lp.grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.bt_girar = ttk.Button(lp, command=self.alternar_rotacao)
        self.bt_girar.pack(side="left")
        self.bt_tirar = ttk.Button(lp, command=self.tirar_rotacao)
        self.bt_tirar.pack(side="left", padx=(4, 0))
        self.bt_sep = ttk.Button(lp, command=self.alternar_separar)
        self.bt_sep.pack(side="left", padx=(4, 0))
        self.bt_lixo = ttk.Button(lp, command=self.remover)
        self.bt_lixo.pack(side="left", padx=(4, 0))
        Dica(self.bt_sep, "Separar as pe\u00e7as soltas do arquivo (\u2702 na lista; dist\u00e2ncia na aba Encaixe). Clique de novo para desfazer")
        Dica(self.bt_girar, "Girar: cada clique alterna entre 180\u00b0 e 90\u00b0")
        Dica(self.bt_tirar, "Tirar a rota\u00e7\u00e3o")
        Dica(self.bt_lixo, "Excluir da lista")
        self.lbl_rot = ttk.Label(lp, text="", width=10)
        self.lbl_rot.pack(side="left", padx=(8, 0))
        ttk.Label(lp, text="Quantidade").pack(side="left", padx=(10, 4))
        self.ed_fixa = tk.StringVar()
        self.sp_qtd = ttk.Spinbox(lp, from_=0, to=9999, increment=1, width=6, textvariable=self.ed_fixa,
                                  command=self.aplicar_qtd, justify="center")
        self.sp_qtd.pack(side="left")
        self.sp_qtd.bind("<Return>", lambda e: self.aplicar_qtd())
        self.sp_qtd.bind("<KP_Enter>", lambda e: self.aplicar_qtd())
        self.sp_qtd.bind("<FocusOut>", lambda e: self.aplicar_qtd())
        self.sel_qtd = []             # pecas que estavam selecionadas quando a quantidade foi mostrada
        self.qtd_mostrada = ""
        ttk.Label(aj, text="A quantidade vem da grade; mudando aqui, fica manual (apague o n\u00famero para voltar "
                           "\u00e0 grade). Tamb\u00e9m d\u00e1 para clicar na Rota\u00e7\u00e3o da lista.",
                  style="Dica.TLabel", wraplength=380).grid(row=2, column=0, sticky="w", pady=(4, 0))
        self.estado_ajustes()

    def montar_meio(self, meio):
        R = 26   # espessura das reguas
        cab = ttk.Frame(meio)
        cab.pack(fill="x", pady=(0, 4))
        self.lbl_enc = ttk.Label(cab, text="", style="Info.TLabel")
        self.lbl_enc.pack(side="left", padx=4)
        ttk.Button(cab, text="Ajustar", command=self.zoom_ajustar).pack(side="right")
        self.bt_guias = ttk.Button(cab, text="Limpar guias", command=self.limpar_guias)
        self.bt_guias.pack(side="right", padx=(0, 10))
        Dica(self.bt_guias, "Puxe uma guia clicando e arrastando a r\u00e9gua de cima ou a do lado")
        ttk.Button(cab, text="+", width=3, command=lambda: self.mudar_zoom(1.4)).pack(side="right", padx=2)
        ttk.Button(cab, text="\u2212", width=3, command=lambda: self.mudar_zoom(1 / 1.4)).pack(side="right")
        grade = ttk.Frame(meio)
        grade.pack(fill="both", expand=True)
        canto = tk.Canvas(grade, width=R + 8, height=R, highlightthickness=0)
        canto.grid(row=0, column=0, sticky="nsew")
        self.txt_canto = canto.create_text((R + 8) // 2, R // 2, text="cm", font=("Segoe UI", 7))
        self.canto = canto
        self.regua_x = tk.Canvas(grade, height=R, highlightthickness=0)
        self.regua_x.grid(row=0, column=1, sticky="ew")
        self.regua_y = tk.Canvas(grade, width=R + 8, highlightthickness=0)
        self.regua_y.grid(row=1, column=0, sticky="ns")
        self.canvas = tk.Canvas(grade, highlightthickness=0, closeenough=4.0)   # guia fina facil de pegar
        self.canvas.grid(row=1, column=1, sticky="nsew")
        sy = ttk.Scrollbar(grade, orient="vertical", command=self.rolar_y)
        sy.grid(row=1, column=2, sticky="ns")
        sx = ttk.Scrollbar(grade, orient="horizontal", command=self.rolar_x)
        sx.grid(row=2, column=1, sticky="ew")
        self.sy, self.sx = sy, sx
        self.canvas.configure(yscrollcommand=self.ao_rolar_y, xscrollcommand=self.ao_rolar_x)
        grade.rowconfigure(1, weight=1)
        grade.columnconfigure(1, weight=1)
        self.canvas.bind("<Configure>", lambda e: self.desenhar_previa())
        self.canvas.bind("<MouseWheel>", self.roda)
        self.canvas.bind("<Button-4>", lambda e: self.canvas.yview_scroll(-3, "units"))
        self.canvas.bind("<Button-5>", lambda e: self.canvas.yview_scroll(3, "units"))
        self.canvas.bind("<Motion>", self.mostrar_posicao)
        self.regua_x.bind("<Configure>", lambda e: self.desenhar_reguas())
        # guias (como no Photoshop): puxa da regua de cima = guia deitada; da regua do lado = guia em pe
        self.guias = []          # [("h" ou "v", cm)]
        self.arrasto = None
        for rg, tipo in ((self.regua_x, "h"), (self.regua_y, "v")):
            rg.configure(cursor="sb_v_double_arrow" if tipo == "h" else "sb_h_double_arrow")
            rg.bind("<ButtonPress-1>", lambda e, t=tipo: self.guia_comecar(t, None, e))
            rg.bind("<B1-Motion>", self.guia_mover)
            rg.bind("<ButtonRelease-1>", self.guia_soltar)
        self.canvas.tag_bind("guia", "<ButtonPress-1>", self.guia_pegar)
        self.canvas.tag_bind("guia", "<Double-Button-1>", self.guia_digitar)
        self.canvas.tag_bind("guia", "<Enter>", lambda e: self.canvas.configure(cursor="fleur"))
        self.canvas.tag_bind("guia", "<Leave>", lambda e: self.canvas.configure(cursor=""))
        self.canvas.bind("<B1-Motion>", self.guia_mover)
        self.canvas.bind("<ButtonRelease-1>", self.guia_soltar)
        self.regua_y.bind("<Configure>", lambda e: self.desenhar_reguas())

    def montar_direita(self, dirp):
        nb = ttk.Notebook(dirp, width=330)
        nb.pack(fill="both", expand=True)
        self.abas = nb
        c = self.cfg
        self.v_modo = tk.StringVar(value="novo")
        self.v_larg = tk.StringVar(value=c.get("largura", "150"))
        self.v_nome = tk.StringVar(value=c.get("nome", "ENCAIXE"))
        self.v_comp = tk.StringVar(value=c.get("comprimento", "300"))
        self.v_saida = tk.StringVar(value=c.get("pastaSaida", ""))
        self.impressoras = [dict(nome=str(i.get("nome", "")), pasta=str(i.get("pasta", "")))
                            for i in c.get("impressoras", []) if isinstance(i, dict)]
        if not self.impressoras and c.get("pastaRip"):
            # pasta quente da versao anterior vira a primeira impressora
            self.impressoras = [dict(nome="Impressora 1", pasta=c["pastaRip"])]
            c["impressoras"] = self.impressoras
            gravar_cfg(c)
        self.v_esp = tk.StringVar(value=c.get("distancia", "4"))
        self.v_tol = tk.StringVar(value=c.get("tolerancia", "32"))
        self.v_pri = tk.StringVar()
        self.v_par = tk.BooleanVar(value=c.get("parMangas", True))
        self.v_vaos = tk.BooleanVar(value=c.get("vaos", True))
        self.v_sep = tk.BooleanVar(value=c.get("separarTodos", False))
        self.v_sep_mm = tk.StringVar(value=c.get("separarMm", "1"))
        self.bases = []
        self.v_larg.trace_add("write", lambda *a: self.desenhar_previa() if self.res is None else None)

        # ---------- aba 1: arquivo ----------
        po = ttk.Frame(nb, padding=10)
        nb.add(po, text=" Arquivo ")
        ttk.Radiobutton(po, text="Criar encaixe novo", value="novo", variable=self.v_modo,
                        command=self.estado_modo).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(po, text="Largura do tecido (cm):").grid(row=1, column=0, sticky="w", padx=(20, 4), pady=2)
        self.ed_larg = ttk.Entry(po, textvariable=self.v_larg, width=8)
        self.ed_larg.grid(row=1, column=1, sticky="w")
        ttk.Label(po, text="Nome:").grid(row=2, column=0, sticky="w", padx=(20, 4), pady=2)
        self.ed_nome = ttk.Entry(po, textvariable=self.v_nome, width=18)
        self.ed_nome.grid(row=2, column=1, sticky="w")
        ttk.Radiobutton(po, text="Continuar encaixe j\u00e1 salvo\n(preenche os espa\u00e7os em branco)", value="continuar",
                        variable=self.v_modo, command=self.estado_modo).grid(row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))
        lb = ttk.Frame(po)
        lb.grid(row=4, column=0, columnspan=2, sticky="w", padx=(20, 0), pady=2)
        self.bt_base = ttk.Button(lb, text="Escolher TIFF/JPEG...", command=self.escolher_bases)
        self.bt_base.pack(side="left")
        self.bt_base2 = ttk.Button(lb, text="Colar caminho...", command=lambda: self.colar_caminho(bases=True))
        self.bt_base2.pack(side="left", padx=4)
        self.lbl_bases = ttk.Label(po, text="", style="Dica.TLabel", wraplength=290)
        self.lbl_bases.grid(row=5, column=0, columnspan=2, sticky="w", padx=(20, 0))
        ttk.Separator(po).grid(row=6, column=0, columnspan=2, sticky="ew", pady=10)
        ttk.Label(po, text="Comprimento m\u00e1ximo (cm):").grid(row=7, column=0, sticky="w", pady=2)
        ttk.Entry(po, textvariable=self.v_comp, width=8).grid(row=7, column=1, sticky="w")
        ttk.Label(po, text="At\u00e9 %d cm. Passou disso, continua em outro arquivo." % processo.comp_max_cm(),
                  style="Dica.TLabel", wraplength=290).grid(row=8, column=0, columnspan=2, sticky="w")
        ttk.Separator(po).grid(row=9, column=0, columnspan=2, sticky="ew", pady=10)
        ttk.Label(po, text="Impressoras do RIP (Edge Print):").grid(row=10, column=0, columnspan=2, sticky="w")
        fi = ttk.Frame(po)
        fi.grid(row=11, column=0, columnspan=2, sticky="ew", pady=2)
        self.lista_imp = ttk.Treeview(fi, columns=("pasta",), show="tree headings", selectmode="browse", height=4)
        self.lista_imp.heading("#0", text="Nome")
        self.lista_imp.heading("pasta", text="Pasta quente")
        self.lista_imp.column("#0", width=110, minwidth=60)
        self.lista_imp.column("pasta", width=190, minwidth=80)
        si = ttk.Scrollbar(fi, orient="vertical", command=self.lista_imp.yview)
        self.lista_imp.configure(yscrollcommand=si.set)
        self.lista_imp.pack(side="left", fill="both", expand=True)
        si.pack(side="left", fill="y")
        self.lista_imp.bind("<Double-1>", lambda e: self.editar_impressora())
        bi = ttk.Frame(po)
        bi.grid(row=12, column=0, columnspan=2, sticky="e")
        ttk.Button(bi, text="+ Adicionar", command=lambda: self.dialogo_impressora(None)).pack(side="left")
        ttk.Button(bi, text="Editar", command=self.editar_impressora).pack(side="left", padx=4)
        ttk.Button(bi, text="Remover", command=self.remover_impressora).pack(side="left")
        ttk.Label(po, text="Cada impressora tem a sua pasta quente. \"Enviar para o RIP\" pergunta para qual mandar. "
                           "Pode colar caminho de rede (ex.: \\\\PC-RIP\\Impressora 1).",
                  style="Dica.TLabel", wraplength=290).grid(row=13, column=0, columnspan=2, sticky="w", pady=(2, 0))
        self.mostrar_impressoras()
        po.columnconfigure(1, weight=1)
        self.estado_modo()

        # ---------- aba 2: como encaixar ----------
        pc = ttk.Frame(nb, padding=10)
        nb.add(pc, text=" Encaixe ")
        ttk.Label(pc, text="Espa\u00e7o entre as pe\u00e7as (mm):").grid(row=0, column=0, sticky="w", pady=2)
        ttk.Entry(pc, textvariable=self.v_esp, width=6).grid(row=0, column=1, sticky="w")
        ttk.Label(pc, text="Toler\u00e2ncia do branco (0 a 255):").grid(row=1, column=0, sticky="w", pady=2)
        ttk.Entry(pc, textvariable=self.v_tol, width=6).grid(row=1, column=1, sticky="w")
        ttk.Label(pc, text="Prioridade:").grid(row=2, column=0, columnspan=2, sticky="w", pady=(10, 2))
        self.opcoes_pri = ["Menor comprimento poss\u00edvel", "Organizado por pe\u00e7a (mais uniforme)"]
        cb = ttk.Combobox(pc, textvariable=self.v_pri, values=self.opcoes_pri, state="readonly", width=36)
        cb.grid(row=3, column=0, columnspan=2, sticky="w")
        self.v_pri.set(self.opcoes_pri[1 if c.get("prioridade") == "organizado" else 0])
        ttk.Checkbutton(pc, text="Par de mangas: DIR em p\u00e9 + ESQ girada\n180\u00b0, lado a lado",
                        variable=self.v_par).grid(row=4, column=0, columnspan=2, sticky="w", pady=(10, 2))
        ttk.Checkbutton(pc, text="Encaixar pe\u00e7as nos v\u00e3os das outras",
                        variable=self.v_vaos).grid(row=5, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Label(pc, text="Separar pe\u00e7as soltas com branco de (mm):").grid(row=6, column=0, sticky="w", pady=(10, 2))
        ttk.Spinbox(pc, from_=1, to=50, increment=0.5, width=5, textvariable=self.v_sep_mm,
                    justify="center").grid(row=6, column=1, sticky="w", pady=(10, 2))
        ttk.Checkbutton(pc, text="Separar as pe\u00e7as soltas de todos os arquivos\n(sen\u00e3o, s\u00f3 os marcados com \u2702)",
                        variable=self.v_sep, command=self.redesenhar).grid(row=7, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Label(pc, text="As fileiras come\u00e7am na DIREITA (a sobra fica do lado esquerdo).",
                  style="Dica.TLabel", wraplength=290).grid(row=8, column=0, columnspan=2, sticky="w", pady=(10, 0))

        # ---------- aba 3: relatorio ----------
        pr = ttk.Frame(nb, padding=4)
        nb.add(pr, text=" Relat\u00f3rio ")
        self.texto = tk.Text(pr, wrap="word", font=("Consolas", 9), width=40)
        sr = ttk.Scrollbar(pr, orient="vertical", command=self.texto.yview)
        self.texto.configure(yscrollcommand=sr.set, state="disabled")
        sr.pack(side="right", fill="y")
        self.texto.pack(fill="both", expand=True)

    # ------------------------------------------------------------ aparencia clara / escura
    def trocar_tema(self):
        self.escuro = not self.escuro
        self.cfg["escuro"] = self.escuro
        gravar_cfg(self.cfg)
        self.cor = tema.aplicar(self.raiz, self.escuro, self.tema_claro)
        self.pintar()
        self.desenhar_previa()

    def pintar_texto(self, t):
        if self.escuro:
            t.configure(background=self.cor["campo"], foreground=self.cor["texto"], insertbackground=self.cor["texto"],
                        selectbackground=self.cor["selecao"], highlightthickness=0, relief="flat")
        else:
            t.configure(background="#ffffff", foreground="#000000", insertbackground="#000000",
                        selectbackground="#0078d7", highlightthickness=1, relief="sunken")

    def pintar(self):
        """Cores dos widgets que o tema do ttk nao alcanca."""
        c = self.cor
        self.bt_tema.config(text="\u2600 Modo claro" if self.escuro else "\U0001F319 Modo escuro")
        for cv in (self.canto, self.regua_x, self.regua_y):
            cv.configure(background=c["regua"])
        self.canto.itemconfigure(self.txt_canto, fill=c["dica"])
        self.canvas.configure(background=c["previa"])
        self.faixa.configure(background=c["faixa"])
        self.lbl_faixa.configure(background=c["faixa"], foreground=c["faixa_txt"])
        self.pintar_texto(self.texto)
        self.lista.tag_configure("zero", foreground=c["zero"])
        self.lista.tag_configure("semtam", foreground=c["aviso"])
        self.ic_girar = ImageTk.PhotoImage(icones.girar(22, c["icone"]))
        self.ic_tirar = ImageTk.PhotoImage(icones.tirar_giro(22))
        self.ic_lixo = ImageTk.PhotoImage(icones.lixeira(22))
        self.bt_girar.configure(image=self.ic_girar)
        self.bt_tirar.configure(image=self.ic_tirar)
        self.bt_lixo.configure(image=self.ic_lixo)
        self.ic_sep = ImageTk.PhotoImage(icones.tesoura(22, c["icone"]))
        self.bt_sep.configure(image=self.ic_sep)
        self.desenhar_reguas()

    # ------------------------------------------------------------ previa com reguas
    def px_por_cm(self):
        """Pixels da tela por cm do tecido, no zoom atual."""
        return self.z_atual * (DPI_ARQ / 2.54) / self.ESCALA

    def largura_px_arquivo(self):
        if self.res is not None:
            return self.res.larguraPx
        return int(round(numero(self.v_larg.get(), 150) / 2.54 * DPI_ARQ))

    def desenhar_previa(self):
        if not hasattr(self, "canvas"):
            return
        cv = self.canvas
        cv.delete("all")
        cw = max(100, cv.winfo_width())
        ch = max(100, cv.winfo_height())
        M = self.MARGEM
        larg_arq = self.largura_px_arquivo()
        tem = self.res is not None and bool(self.res.rolos)
        if tem:
            # todos os encaixes um embaixo do outro, separados so por uma linha
            alturas = [r.ext * calculo.CELULA for r in self.res.rolos]
            alt_arq = sum(alturas)
        else:
            alt_arq = int(round(numero(self.v_comp.get(), 300) / 2.54 * DPI_ARQ))
        w10 = max(1, larg_arq // self.ESCALA)
        h10 = max(1, alt_arq // self.ESCALA)
        ajuste = (cw - 2 * M) / float(w10)
        z = ajuste if self.zoom is None else self.zoom
        self.z_atual = z
        w = max(1, int(w10 * z))
        h = max(1, int(h10 * z))
        if tem:
            esc = z / self.ESCALA          # px da tela por px do arquivo
            cv.create_rectangle(M + 4, M + 4, M + w + 4, M + h + 4, fill=self.cor["sombra"], outline="", tags="sombra")
            self.limites = []              # (y inicial, y final) de cada encaixe, em px da tela
            acum = 0
            for k, alt in enumerate(alturas):
                if k not in self.imagens:
                    self.imagens[k] = processo.previa(self.res, k, escala=self.ESCALA)
                y0 = int(round(acum * esc))
                y1 = int(round((acum + alt) * esc))
                acum += alt
                self.limites.append((y0, y1))
            self.larg_tela = w
            for k, (y0, y1) in enumerate(self.limites):
                if k > 0:
                    cv.create_line(M - 12, M + y0, M + w + 12, M + y0, fill="#e0301e", width=2, dash=(8, 4))
                t = cv.create_text(M + w - 6, M + y0 + 5, text="Encaixe %d" % (k + 1), anchor="ne",
                                   fill="#ffffff", font=("Segoe UI", 8, "bold"))
                bx = cv.bbox(t)
                fundo = cv.create_rectangle(bx[0] - 4, bx[1] - 2, bx[2] + 4, bx[3] + 2, fill="#e0301e", outline="")
                cv.tag_lower(fundo, t)
            cv.create_rectangle(M - 1, M - 1, M + w, M + h, outline=self.cor["borda"])
        else:
            self.limites = []
            # tecido vazio: largura escolhida e comprimento maximo
            cv.create_rectangle(M, M, M + w, M + h, fill="#ffffff", outline=self.cor["borda"])
            msg = ("Adicione as pe\u00e7as \u00e0 esquerda e clique em  \u25b6 Calcular encaixe"
                   if not (self.res is not None and not self.res.rolos) else "Nenhuma pe\u00e7a entrou no encaixe")
            cv.create_text(M + w // 2, M + min(h, ch) // 2, text=msg, fill=self.cor["vazio_txt"], font=("Segoe UI", 11),
                           width=max(120, w - 40))
        cv.configure(scrollregion=(0, 0, max(cw, w + 2 * M), h + 2 * M))
        self.desenhar_imagens()
        self.desenhar_guias()
        self.desenhar_reguas()

    # ------------------------------------------------------------ guias
    def _cm_do_ponteiro(self, tipo, e):
        """Posicao (cm) do ponteiro na previa e se ele esta dentro da area da previa."""
        cv = self.canvas
        x = e.x_root - cv.winfo_rootx()
        y = e.y_root - cv.winfo_rooty()
        dentro = 0 <= x < cv.winfo_width() and 0 <= y < cv.winfo_height()
        ppc = self.px_por_cm()
        if tipo == "h":
            cm = (cv.canvasy(y) - self.MARGEM) / ppc
        else:
            cm = (cv.canvasx(x) - self.MARGEM) / ppc
        return max(0.0, round(cm, 1)), dentro

    def guia_comecar(self, tipo, indice, e):
        if not hasattr(self, "z_atual"):
            return
        self.arrasto = [tipo, indice]
        self.guia_mover(e)

    def guia_pegar(self, e):
        item = self.canvas.find_withtag("current")
        if not item:
            return
        for t in self.canvas.gettags(item[0]):
            if t.startswith("g_"):
                k = int(t[2:])
                self.guia_comecar(self.guias[k][0], k, e)
                return "break"

    def guia_mover(self, e):
        if self.arrasto is None:
            return
        tipo, k = self.arrasto
        cm, dentro = self._cm_do_ponteiro(tipo, e)
        self.canvas.delete("arrasto")
        if dentro:
            self._desenhar_uma(tipo, cm, None, "arrasto")
        if k is not None:
            self.canvas.itemconfigure("g_%d" % k, state="hidden")
        self.status_pos = "   |   guia: %s cm%s" % (("%.1f" % cm).replace(".", ","),
                                                   "" if dentro else "  (solte fora da pr\u00e9via para apagar)")
        self.atualizar_status()

    def guia_soltar(self, e):
        if self.arrasto is None:
            return
        tipo, k = self.arrasto
        self.arrasto = None
        self.canvas.delete("arrasto")
        cm, dentro = self._cm_do_ponteiro(tipo, e)
        if k is not None:
            if dentro:
                self.guias[k] = (tipo, cm)
            else:
                del self.guias[k]            # levou de volta para a regua: apaga
        elif dentro:
            self.guias.append((tipo, cm))
        self.status_pos = ""
        self.desenhar_guias()
        self.atualizar_status()

    def guia_digitar(self, e):
        from tkinter import simpledialog
        item = self.canvas.find_withtag("current")
        k = next((int(t[2:]) for t in (self.canvas.gettags(item[0]) if item else ()) if t.startswith("g_")), None)
        if k is None:
            return
        self.arrasto = None
        tipo, cm = self.guias[k]
        v = simpledialog.askstring(TITULO, "Posi\u00e7\u00e3o da guia (cm a partir do zero):",
                                   initialvalue=("%.1f" % cm).replace(".", ","), parent=self.raiz)
        if v is None:
            self.desenhar_guias()
            return
        try:
            self.guias[k] = (tipo, max(0.0, float(v.replace(",", ".").strip())))
        except ValueError:
            pass
        self.desenhar_guias()
        return "break"

    def limpar_guias(self):
        self.guias = []
        self.desenhar_guias()

    def _desenhar_uma(self, tipo, cm, k, tag):
        cv = self.canvas
        M = self.MARGEM
        p = M + cm * self.px_por_cm()
        sr = cv.cget("scrollregion").split()
        largura = float(sr[2]) if sr else cv.winfo_width()
        altura = float(sr[3]) if sr else cv.winfo_height()
        tags = (tag,) if k is None else (tag, "g_%d" % k)
        cor = "#00b4ff"
        txt = ("%.1f cm" % cm).replace(".", ",")
        if tipo == "h":
            cv.create_line(0, p, largura, p, fill=cor, width=2, tags=tags)
            t = cv.create_text(cv.canvasx(4), p - 2, text=txt, anchor="sw", fill=cor,
                               font=("Segoe UI", 8, "bold"), tags=tags)
        else:
            cv.create_line(p, 0, p, altura, fill=cor, width=2, tags=tags)
            t = cv.create_text(p + 3, cv.canvasy(4), text=txt, anchor="nw", fill=cor,
                               font=("Segoe UI", 8, "bold"), tags=tags)
        bx = cv.bbox(t)
        if bx:
            f = cv.create_rectangle(bx[0] - 2, bx[1] - 1, bx[2] + 2, bx[3] + 1, fill="#1b1b1b", outline="", tags=tags)
            cv.tag_lower(f, t)

    def desenhar_guias(self):
        if not hasattr(self, "z_atual"):
            return
        self.canvas.delete("guia")
        for k, (tipo, cm) in enumerate(self.guias):
            self._desenhar_uma(tipo, cm, k, "guia")
        self.bt_guias.state(["!disabled"] if self.guias else ["disabled"])

    def desenhar_imagens(self):
        """Poe na previa so o pedaco dos encaixes que esta na tela (mais uma margem), para o zoom
        alto nao precisar de uma imagem gigante na memoria."""
        self._pendente_img = None
        cv = self.canvas
        cv.delete("img")
        self.fotos = []
        if not (self.res is not None and self.res.rolos and self.limites):
            return
        M = self.MARGEM
        w = self.larg_tela
        vw = max(100, cv.winfo_width())
        vh = max(100, cv.winfo_height())
        vx0 = cv.canvasx(0) - M - vw // 2
        vx1 = cv.canvasx(vw) - M + vw // 2
        vy0 = cv.canvasy(0) - M - vh // 2
        vy1 = cv.canvasy(vh) - M + vh // 2
        x0, x1 = max(0, int(vx0)), min(w, int(vx1) + 1)
        if x1 <= x0:
            return
        met = Image.Resampling.BILINEAR if self.z_atual < 1 else Image.Resampling.NEAREST
        for k, (y0, y1) in enumerate(self.limites):
            a, b = max(y0, int(vy0)), min(y1, int(vy1) + 1)
            if b <= a or y1 <= y0:
                continue
            img = self.imagens.get(k)
            if img is None:
                continue
            fx = img.width / float(w)
            fy = img.height / float(y1 - y0)
            caixa = (x0 * fx, (a - y0) * fy, x1 * fx, (b - y0) * fy)
            foto = ImageTk.PhotoImage(img.resize((x1 - x0, b - a), met, box=caixa))
            self.fotos.append(foto)
            cv.create_image(M + x0, M + a, image=foto, anchor="nw", tags="img")
        # as imagens ficam embaixo das linhas e dos nomes dos encaixes, mas em cima da sombra
        cv.tag_lower("img")
        cv.tag_lower("sombra")

    def agendar_imagens(self):
        if getattr(self, "_pendente_img", None) is None:
            self._pendente_img = self.raiz.after(40, self.desenhar_imagens)

    def desenhar_reguas(self):
        if not hasattr(self, "z_atual"):
            return
        ppc = self.px_por_cm()
        if ppc <= 0:
            return
        M = self.MARGEM
        # passo das marcas e dos numeros conforme o zoom
        passos = [1, 2, 5, 10, 20, 50, 100, 200]
        num = next((p for p in passos if p * ppc >= 48), 500)
        marca = next((p for p in passos if p * ppc >= 7), num)
        for rg, horiz in ((self.regua_x, True), (self.regua_y, False)):
            rg.delete("all")
            tam = rg.winfo_width() if horiz else rg.winfo_height()
            esp = rg.winfo_height() if horiz else rg.winfo_width()
            ini_frac = (self.canvas.xview() if horiz else self.canvas.yview())[0]
            sr = self.canvas.cget("scrollregion").split()
            total = float(sr[2] if horiz else sr[3]) if sr else 1.0
            desloc = ini_frac * total - M        # posicao (px da tela) do zero da regua
            cm0 = max(0, int(desloc / ppc) // marca * marca)
            cmv = cm0
            limite = (self.largura_px_arquivo() / DPI_ARQ * 2.54) if horiz else 1e9
            while True:
                p = cmv * ppc - desloc
                if p > tam or cmv > limite + 0.01:
                    break
                grande = (cmv % num == 0)
                L = esp * (0.55 if grande else 0.25)
                if horiz:
                    rg.create_line(p, esp, p, esp - L, fill=self.cor["regua_traco"])
                    if grande:
                        rg.create_text(p + 2, 2, text=str(cmv), anchor="nw", fill=self.cor["regua_num"], font=("Segoe UI", 7))
                else:
                    rg.create_line(esp, p, esp - L, p, fill=self.cor["regua_traco"])
                    if grande:
                        rg.create_text(2, p + 1, text=str(cmv), anchor="nw", fill=self.cor["regua_num"], font=("Segoe UI", 7))
                cmv += marca
            if not horiz:
                for (y0, y1) in getattr(self, "limites", [])[1:]:
                    p = y0 + M - (ini_frac * total)
                    if 0 <= p <= tam:
                        rg.create_line(0, p, esp, p, fill="#e0301e", width=2)
            if horiz:
                rg.create_line(0, esp - 1, tam, esp - 1, fill=self.cor["regua_borda"])
            else:
                rg.create_line(esp - 1, 0, esp - 1, tam, fill=self.cor["regua_borda"])

    def rolar_y(self, *a):
        self.canvas.yview(*a)

    def rolar_x(self, *a):
        self.canvas.xview(*a)

    def ao_rolar_y(self, a, b):
        self.sy.set(a, b)
        self.desenhar_reguas()
        self.agendar_imagens()
        if self.guias and self.arrasto is None:
            self.desenhar_guias()

    def ao_rolar_x(self, a, b):
        self.sx.set(a, b)
        self.desenhar_reguas()
        self.agendar_imagens()
        if self.guias and self.arrasto is None:
            self.desenhar_guias()

    def roda(self, e):
        if e.state & 0x0004:      # Ctrl + roda = zoom
            self.mudar_zoom(1.2 if e.delta > 0 else 1 / 1.2)
        else:
            self.canvas.yview_scroll(int(-e.delta / 120) * 3, "units")

    def mudar_zoom(self, f):
        z = self.z_atual if self.zoom is None else self.zoom
        self.zoom = max(0.05, min(8.0, z * f))
        self.desenhar_previa()

    def zoom_ajustar(self):
        self.zoom = None
        self.desenhar_previa()

    def mostrar_posicao(self, e):
        if not hasattr(self, "z_atual"):
            return
        ppc = self.px_por_cm()
        x = (self.canvas.canvasx(e.x) - self.MARGEM) / ppc
        y = (self.canvas.canvasy(e.y) - self.MARGEM) / ppc
        larg_cm = self.largura_px_arquivo() / DPI_ARQ * 2.54
        if 0 <= x <= larg_cm and y >= 0:
            yt = self.canvas.canvasy(e.y) - self.MARGEM
            qual = ""
            for k, (y0, y1) in enumerate(getattr(self, "limites", [])):
                if y0 <= yt < y1:
                    yl = (yt - y0) / ppc
                    qual = "encaixe %d: %s cm do in\u00edcio  \u00b7  " % (k + 1, ("%.1f" % yl).replace(".", ","))
                    break
            self.status_pos = "   |   %scursor: %s \u00d7 %s cm" % (qual, ("%.1f" % x).replace(".", ","), ("%.1f" % y).replace(".", ","))
        else:
            self.status_pos = ""
        self.atualizar_status()

    # ------------------------------------------------------------ estado da barra e do status
    def atualizar_barra(self):
        tem = self.res is not None and bool(self.res.rolos)
        n = len(self.res.rolos) if tem else 0
        self.bt_salvar.state(["!disabled"] if tem else ["disabled"])
        self.bt_rip.state(["!disabled"] if tem else ["disabled"])
        self.bt_limpar.state(["!disabled"] if self.res is not None and self.continuando is None else ["disabled"])
        self.bt_add.state(["!disabled"] if tem and self.continuando is None else ["disabled"])
        if tem:
            tot = sum(calculo.cm(r.ext) for r in self.res.rolos)
            pecas = sum(len(r.itens) for r in self.res.rolos)
            self.lbl_enc.config(text="%d encaixe(s)  \u00b7  %d pe\u00e7as  \u00b7  total %s cm" % (
                n, pecas, ("%.1f" % tot).replace(".", ",")))
        else:
            self.lbl_enc.config(text="Sem encaixe calculado")
        self.atualizar_status()

    def atualizar_status(self):
        partes = []
        if self.res is not None and self.res.rolos:
            tot = sum(calculo.cm(r.ext) for r in self.res.rolos)
            partes.append("%d encaixe(s), total %s m" % (len(self.res.rolos), ("%.2f" % (tot / 100.0)).replace(".", ",")))
            if self.salvos:
                partes.append(("enviado para o RIP (%s)" % self.salvos_rip if self.salvos_rip else "salvo em " + self.res.opcoes.pasta_saida))
            else:
                partes.append("ainda n\u00e3o salvo")
        else:
            partes.append("Largura %s cm" % self.v_larg.get())
        if self.enviados:
            pegos = sum(1 for e in self.enviados if e[1])
            if pegos == len(self.enviados):
                partes.append("RIP: %d arquivo(s) pego(s) pelo RIP" % pegos)
            else:
                partes.append("RIP: %d enviado(s), %d pego(s) pelo RIP, %d esperando na pasta" % (
                    len(self.enviados), pegos, len(self.enviados) - pegos))
        self.status.config(text="   |   ".join(partes) + getattr(self, "status_pos", ""))

    def mostrar_relatorio(self, extra=None):
        if self.res is None:
            L = []
        else:
            nomes_arq = self.salvos or ["Encaixe %d" % (i + 1) for i in range(len(self.res.rolos))]
            L = (extra or []) + processo.relatorio(self.res, nomes_arq)
        self.texto.config(state="normal")
        self.texto.delete("1.0", "end")
        self.texto.insert("1.0", "\n".join(L))
        self.texto.config(state="disabled")

    def mostrar_resultado(self, res):
        """Novo encaixe calculado: aparece no meio da tela."""
        if self.res is not None and self.res is not res and self.res.pasta_tmp != res.pasta_tmp:
            self.res.limpar()
        self.res = res
        self.salvos = []
        self.salvos_rip = None
        self.imagens = {}
        self.desenhar_previa()
        self.canvas.yview_moveto(0)
        self.mostrar_relatorio()
        self.atualizar_barra()

    # ------------------------------------------------------------ adicionar pecas ao encaixe calculado
    def comecar_adicionar(self):
        if self.res is not None and self.res.rolos:
            self.adicionar_ao_encaixe(self.res)

    def adicionar_ao_encaixe(self, res):
        self.continuando = res
        self.guardado = (self.moldes, {t: v.get() for t, v in self.campos.items()})
        self.moldes = []
        for v in self.campos.values():
            v.set("")
        tot = sum(calculo.cm(r.ext) for r in res.rolos)
        self.lbl_faixa.config(text="Adicionando pe\u00e7as aos %d encaixe(s) calculados (%s cm). Coloque s\u00f3 as pe\u00e7as NOVAS "
                                   "na lista e clique em Calcular:\nelas entram nos espa\u00e7os em branco do encaixe 1, "
                                   "depois do 2..., e o que sobrar vai para um arquivo novo." % (
                                       len(res.rolos), ("%.1f" % tot).replace(".", ",")))
        self.faixa.pack(fill="x", before=self.corpo)
        self.redesenhar()
        self.atualizar_barra()

    def _sair_adicionar(self, restaurar):
        self.faixa.pack_forget()
        if restaurar and self.guardado is not None:
            self.moldes, g = self.guardado
            for t, v in g.items():
                self.campos[t].set(v)
        self.guardado = None
        self.continuando = None
        self.redesenhar()
        self.atualizar_barra()

    def limpar_encaixe(self):
        """Tira o encaixe calculado da tela. A lista de pecas e a grade continuam."""
        if self.res is None or self.continuando is not None:
            return
        if self.res.rolos and not self.salvos:
            if not messagebox.askyesno(TITULO, "O encaixe calculado ainda n\u00e3o foi salvo.\n\nLimpar mesmo assim?"):
                return
        self.res.limpar()
        self.res = None
        self.salvos = []
        self.salvos_rip = None
        self.imagens = {}
        self.zoom = None
        self.desenhar_previa()
        self.canvas.yview_moveto(0)
        self.mostrar_relatorio()
        self.atualizar_barra()

    def desistir_adicionar(self):
        self._sair_adicionar(True)

    def sair(self):
        if self.res is not None and self.res.rolos and not self.salvos:
            if not messagebox.askyesno(TITULO, "O encaixe calculado ainda n\u00e3o foi salvo. Fechar mesmo assim?"):
                return
        if self.res is not None:
            self.res.limpar()
        self.raiz.destroy()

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
        for b in (self.bt_girar, self.bt_tirar, self.bt_sep, self.bt_lixo, self.sp_qtd):
            b.state(["!disabled"] if n else ["disabled"])
        rots = set(texto_rotacao(m.girar, m.deitar) for m in s)
        self.lbl_rot.config(text=("" if not rots else (rots.pop() if len(rots) == 1 else "v\u00e1rias")))

    def clique_lista(self, ev):
        """Clique na coluna Rotação troca so aquela linha."""
        if self.lista.identify_region(ev.x, ev.y) != "cell":
            return
        col = self.lista.identify_column(ev.x)
        iid = self.lista.identify_row(ev.y)
        if not iid or col != "#4":
            return
        m = self.moldes[int(iid)]
        # cada clique passa para a proxima: sem rotacao -> 180 -> 90 -> 270 -> sem rotacao
        ordem = [(False, False), (True, False), (False, True), (True, True)]
        g, d = ordem[(ordem.index((m.girar, m.deitar)) + 1) % 4]
        m.girar, m.deitar = g, d
        (self.giram.add if g else self.giram.discard)(nomes.base_giro(m.nome))
        (self.deitam.add if d else self.deitam.discard)(nomes.base_giro(m.nome))
        self.redesenhar()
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
            self.lista.insert("", "end", iid=iid, text=("\u2702 " if m.separar or self.v_sep.get() else "") + os.path.basename(m.arquivo), tags=tags,
                              values=(m.tam or "?", "-" if m.fixa is not None else m.por,
                                      str(q) + (" (manual)" if m.fixa is not None else ""),
                                      texto_rotacao(m.girar, m.deitar)))
            if iid in sel:
                self.lista.selection_add(iid)
        self.lbl_total.config(text="Grade: %d unidade(s)  |  %d JPEG  |  %d pe\u00e7a(s) no encaixe" % (
            sum(g.values()), len(self.moldes), total))
        av = []
        if sem_tam:
            av.append("%d arquivo(s) sem tamanho no nome (\"?\") entram 1 vez: confira a Quantidade" % sem_tam)
        if zerados:
            av.append("%d arquivo(s) com quantidade 0 (n\u00e3o entram)" % zerados)
        self.lbl_aviso.config(text="  |  ".join(av))
        try:
            digitando = self.raiz.focus_get() is self.sp_qtd
        except (KeyError, tk.TclError):
            digitando = False
        if not digitando:
            self.mostrar_qtd()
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
                                          bg in self.giram, bg in self.deitam, bg in self.separam))
            n += 1
        self.moldes.sort(key=lambda m: (nomes.ordem_tam(m.tam), m.nome.lower()))
        self.redesenhar()
        return n

    def ativar_arrastar(self, w):
        """Arrastar JPEG ou pastas do Explorador de Arquivos para a lista (tkinterdnd2)."""
        try:
            from tkinterdnd2 import DND_FILES, TkinterDnD
            if not getattr(self.raiz, "_dnd_ok", False):
                TkinterDnD.require(self.raiz)
                self.raiz._dnd_ok = True
            w.drop_target_register(DND_FILES)
            w.dnd_bind("<<Drop>>", self.soltar_arquivos)
            return True
        except Exception:
            return False

    def soltar_arquivos(self, e):
        caminhos = self.raiz.tk.splitlist(e.data)
        lst, outros = [], 0
        for c in caminhos:
            try:
                if os.path.isdir(c):
                    lst.extend(self.jpegs_da_pasta(c))
                    self.cfg["ultimaPasta"] = c
                elif eh_jpeg(c):
                    lst.append(c)
                    self.cfg["ultimaPasta"] = os.path.dirname(c)
                else:
                    outros += 1
            except OSError:
                outros += 1
        n = self.adicionar(lst)
        msg = "%d JPEG novo(s) adicionado(s) \u00e0 lista." % n
        if outros:
            msg += "  %d arquivo(s) que n\u00e3o s\u00e3o JPEG ficaram de fora." % outros
        self.status_pos = "   |   " + msg
        self.atualizar_status()
        return getattr(e, "action", "copy")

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
        self.pintar_texto(txt)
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
        self.mostrar_qtd()
        self.estado_ajustes()

    def mostrar_qtd(self):
        s = self.selecionados()
        g = self.grade()
        qs = set(self.qtd_de(m, g) for m in s)
        self.sel_qtd = s
        self.qtd_mostrada = str(qs.pop()) if len(qs) == 1 else ""
        self.ed_fixa.set(self.qtd_mostrada)

    def aplicar_qtd(self):
        """Quantidade digitada ou mudada nas setinhas: vale para as pecas selecionadas (fica manual).
        Campo vazio = a quantidade volta a vir da grade."""
        s = self.sel_qtd
        if not s:
            return
        txt = self.ed_fixa.get().strip()
        if txt == self.qtd_mostrada:
            return
        if txt == "":
            for m in s:
                m.fixa = None
        else:
            try:
                q = int(float(txt.replace(",", ".")))
                if q < 0:
                    raise ValueError
            except ValueError:
                self.ed_fixa.set(self.qtd_mostrada)
                return
            for m in s:
                m.fixa = q
        self.redesenhar()
        self.mostrar_qtd()

    def alternar_rotacao(self):
        """Cada clique: 180 graus, depois 90 graus, depois 180 de novo..."""
        s = self.selecionados()
        if not s:
            return
        para_90 = all(m.girar and not m.deitar for m in s)
        for m in s:
            m.girar, m.deitar = (False, True) if para_90 else (True, False)
        self._guardar_rotacao(s)

    def alternar_separar(self):
        s = self.selecionados()
        if not s:
            return
        novo = not all(m.separar for m in s)
        for m in s:
            m.separar = novo
            (self.separam.add if novo else self.separam.discard)(nomes.base_giro(m.nome))
        self.redesenhar()

    def tirar_rotacao(self):
        s = self.selecionados()
        for m in s:
            m.girar = m.deitar = False
        self._guardar_rotacao(s)

    def _guardar_rotacao(self, lst):
        for m in lst:
            (self.giram.add if m.girar else self.giram.discard)(nomes.base_giro(m.nome))
            (self.deitam.add if m.deitar else self.deitam.discard)(nomes.base_giro(m.nome))
        self.redesenhar()

    def remover(self):
        idx = set(int(i) for i in self.lista.selection())
        if not idx:
            return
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
        op.separar_mm = max(1.0, numero(self.v_sep_mm.get(), 1.0))
        return op

    def salvar_cfg(self, op):
        c = self.cfg
        c["giram"] = sorted(self.giram)
        c["deitam"] = sorted(self.deitam)
        c["separam"] = sorted(self.separam)
        c["separarTodos"] = bool(self.v_sep.get())
        c["separarMm"] = self.v_sep_mm.get()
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

    # ------------------------------------------------------------ calcular e salvar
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
            messagebox.showwarning(TITULO, "Escolha o encaixe j\u00e1 salvo (TIFF ou JPEG) que vai ser continuado (aba Arquivo).")
            self.abas.select(0)
            return
        if total > TOTAL_CONFIRMAR and not messagebox.askyesno(
                TITULO, "O encaixe vai ter %d pe\u00e7as. Confere com a grade?\n\nSim = calcular  |  N\u00e3o = voltar e conferir" % total):
            return
        if self.continuando is None and self.res is not None and self.res.rolos and not self.salvos:
            if not messagebox.askyesno(TITULO, "O encaixe que est\u00e1 na tela ainda n\u00e3o foi salvo e ser\u00e1 substitu\u00eddo.\n\n"
                                               "Para s\u00f3 acrescentar pe\u00e7as nele, use \"+ Adicionar pe\u00e7as\".\n\nCalcular um encaixe novo?"):
                return
        op = self.opcoes()
        self.salvar_cfg(op)
        todos = bool(self.v_sep.get())
        itens = [processo.Item(m.arquivo, m.nome, m.tam, self.qtd_de(m, g), m.girar, m.deitar, m.separar or todos)
                 for m in self.moldes]
        anterior = self.continuando

        def fim(tipo, r, det):
            if tipo == "fim":
                if anterior is not None and self.continuando is anterior:
                    self.faixa.pack_forget()
                    self.continuando = None
                    self.guardado = None
                self.mostrar_resultado(r)
            elif tipo == "erro":
                messagebox.showerror(TITULO, "Erro ao calcular:\n%s\n\n%s" % (r, det[-1500:]))

        Trabalho(self.raiz, "Calculando o encaixe",
                 lambda prog, canc: processo.calcular(itens, op, prog, canc, anterior=anterior), fim)

    def salvar(self):
        res = self.res
        if res is None or not res.rolos:
            return
        # sempre pergunta onde salvar (abre na ultima pasta usada)
        ult = self.v_saida.get()
        pasta = filedialog.askdirectory(title="Onde salvar os TIFF e o relat\u00f3rio?",
                                        initialdir=ult if ult and os.path.isdir(ult) else None)
        if not pasta:
            return
        pasta = os.path.normpath(pasta)
        self.v_saida.set(pasta)
        self.cfg["pastaSaida"] = pasta
        gravar_cfg(self.cfg)
        self.gravar_tudo(pasta, rip=False)

    # ------------------------------------------------------------ pasta quente do RIP
    def centralizar(self, d):
        d.update_idletasks()
        r = self.raiz
        x = r.winfo_rootx() + (r.winfo_width() - d.winfo_reqwidth()) // 2
        y = r.winfo_rooty() + (r.winfo_height() - d.winfo_reqheight()) // 3
        d.geometry("+%d+%d" % (max(0, x), max(0, y)))

    def guardar_impressoras(self):
        self.cfg["impressoras"] = self.impressoras
        self.cfg.pop("pastaRip", None)
        gravar_cfg(self.cfg)
        self.mostrar_impressoras()

    def mostrar_impressoras(self):
        lst = self.lista_imp
        lst.delete(*lst.get_children())
        for k, imp in enumerate(self.impressoras):
            lst.insert("", "end", iid=str(k), text=imp["nome"], values=(imp["pasta"],))

    def editar_impressora(self):
        sel = self.lista_imp.selection()
        if not sel:
            messagebox.showinfo(TITULO, "Clique numa impressora da lista para editar.")
            return
        self.dialogo_impressora(int(sel[0]))

    def remover_impressora(self):
        sel = self.lista_imp.selection()
        if not sel:
            messagebox.showinfo(TITULO, "Clique numa impressora da lista para remover.")
            return
        k = int(sel[0])
        if messagebox.askyesno(TITULO, "Remover a impressora \"%s\" da lista?\n(A pasta n\u00e3o \u00e9 apagada.)" % self.impressoras[k]["nome"]):
            del self.impressoras[k]
            self.guardar_impressoras()

    def dialogo_impressora(self, k):
        """Adicionar (k=None) ou editar uma impressora: nome e pasta quente."""
        imp = self.impressoras[k] if k is not None else dict(nome="Impressora %d" % (len(self.impressoras) + 1), pasta="")
        d = tk.Toplevel(self.raiz)
        d.title("Impressora do RIP")
        d.transient(self.raiz)
        d.resizable(False, False)
        f = ttk.Frame(d, padding=12)
        f.pack(fill="both", expand=True)
        v_nome = tk.StringVar(value=imp["nome"])
        v_pasta = tk.StringVar(value=imp["pasta"])
        ttk.Label(f, text="Nome:").grid(row=0, column=0, sticky="w", pady=2)
        en = ttk.Entry(f, textvariable=v_nome, width=30)
        en.grid(row=0, column=1, columnspan=2, sticky="w")
        ttk.Label(f, text="Pasta quente:").grid(row=1, column=0, sticky="w", pady=2)
        ttk.Entry(f, textvariable=v_pasta, width=50).grid(row=1, column=1, sticky="ew")

        def escolher():
            atual = v_pasta.get().strip()
            p = filedialog.askdirectory(parent=d, title="Pasta quente da impressora no Edge Print",
                                        initialdir=atual if atual and os.path.isdir(atual) else None)
            if p:
                v_pasta.set(os.path.normpath(p))

        ttk.Button(f, text="Escolher...", command=escolher).grid(row=1, column=2, padx=(4, 0))

        def ok():
            nome = v_nome.get().strip()
            pasta = v_pasta.get().strip().strip('"').strip()
            if not nome or not pasta:
                messagebox.showwarning(TITULO, "Preencha o nome e a pasta quente.", parent=d)
                return
            outros = [i["nome"].lower() for n, i in enumerate(self.impressoras) if n != k]
            if nome.lower() in outros:
                messagebox.showwarning(TITULO, "J\u00e1 existe uma impressora com esse nome.", parent=d)
                return
            novo = dict(nome=nome, pasta=pasta)
            if k is None:
                self.impressoras.append(novo)
            else:
                self.impressoras[k] = novo
            d.destroy()
            self.guardar_impressoras()

        b = ttk.Frame(f)
        b.grid(row=2, column=0, columnspan=3, pady=(10, 0))
        ttk.Button(b, text="Salvar", command=ok).pack(side="left", padx=4)
        ttk.Button(b, text="Cancelar", command=d.destroy).pack(side="left")
        d.bind("<Return>", lambda e: ok())
        d.bind("<Escape>", lambda e: d.destroy())
        en.focus_set()
        self.centralizar(d)
        d.grab_set()

    def escolher_impressora(self):
        """Janela para escolher a impressora; devolve o indice ou None."""
        d = tk.Toplevel(self.raiz)
        d.title("Enviar para o RIP")
        d.transient(self.raiz)
        d.resizable(False, False)
        f = ttk.Frame(d, padding=14)
        f.pack(fill="both", expand=True)
        res = self.res
        ttk.Label(f, text="Enviar %d encaixe(s) (%s) para qual impressora?" % (
            len(res.rolos), ("%.1f cm" % sum(calculo.cm(r.ext) for r in res.rolos)).replace(".", ",")),
                  style="Info.TLabel").pack(anchor="w", pady=(0, 8))
        v = tk.IntVar(value=int(self.cfg.get("ultimaImpressora", 0)) if int(self.cfg.get("ultimaImpressora", 0)) < len(self.impressoras) else 0)
        for k, imp in enumerate(self.impressoras):
            ttk.Radiobutton(f, text="%s     (%s)" % (imp["nome"], imp["pasta"]), value=k, variable=v).pack(anchor="w", pady=1)
        escolha = [None]

        def ok():
            escolha[0] = v.get()
            d.destroy()

        b = ttk.Frame(f)
        b.pack(pady=(12, 0))
        ttk.Button(b, text="\U0001F5A8 Enviar", command=ok, style="Principal.TButton").pack(side="left", padx=4)
        ttk.Button(b, text="Cancelar", command=d.destroy).pack(side="left")
        d.bind("<Return>", lambda e: ok())
        d.bind("<Escape>", lambda e: d.destroy())
        self.centralizar(d)
        d.focus_set()
        d.grab_set()
        self.raiz.wait_window(d)
        return escolha[0]

    def enviar_rip(self):
        res = self.res
        if res is None or not res.rolos:
            return
        if not self.impressoras:
            messagebox.showwarning(TITULO, "Cadastre a impressora e a pasta quente dela na aba Arquivo, \u00e0 direita "
                                           "(Impressoras do RIP, + Adicionar).")
            self.abas.select(0)
            return
        k = self.escolher_impressora()
        if k is None:
            return
        self.cfg["ultimaImpressora"] = k
        gravar_cfg(self.cfg)
        imp = self.impressoras[k]
        pasta = imp["pasta"]
        try:
            ok = os.path.isdir(pasta)
        except OSError:
            ok = False
        if not ok:
            messagebox.showwarning(TITULO, "A pasta quente da impressora \"%s\" n\u00e3o est\u00e1 dispon\u00edvel:\n%s\n\n"
                                           "Confira se ela abre no Explorador de Arquivos ou edite a impressora na aba Arquivo." % (imp["nome"], pasta))
            self.abas.select(0)
            return
        self.gravar_tudo(os.path.normpath(pasta), rip=imp["nome"])

    def vigiar_rip(self):
        """Confere de tempos em tempos se o RIP ja pegou (tirou da pasta) os arquivos enviados."""
        if getattr(self, "_vigiando", False):
            return
        self._vigiando = True
        inicio = time.time()

        def olhar():
            while time.time() - inicio < 6 * 3600:
                pend = [e for e in list(self.enviados) if not e[1]]
                if not pend:
                    break
                for e in pend:
                    try:
                        if not os.path.exists(e[0]):
                            e[1] = True
                    except OSError:
                        pass
                time.sleep(3)
            self._vigiando = False

        threading.Thread(target=olhar, daemon=True).start()

        def tela():
            try:
                self.atualizar_status()
            except tk.TclError:
                return
            if self._vigiando:
                self.raiz.after(2000, tela)

        self.raiz.after(2000, tela)

    def gravar_tudo(self, pasta, rip):
        """Grava os TIFF (e o relatorio, menos na pasta quente do RIP). Cada TIFF e gravado com outro
        nome e so vira .tif no final, entao o RIP nunca pega um arquivo pela metade."""
        res = self.res
        res.opcoes.pasta_saida = pasta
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
            rel = None if rip else processo.salvar_relatorio(res, pasta, nomes_arq, time.time() - t0)
            return feitos, rel

        def fim(tipo, r, det):
            if tipo == "fim":
                feitos, rel = r
                self.salvos = nomes_arq
                self.salvos_rip = rip
                if rip:
                    self.enviados = [[f, False] for f in feitos]
                    self.mostrar_relatorio(["Enviado para o RIP - %s: %s" % (rip, pasta)] + ["  " + os.path.basename(f) for f in feitos] + [""])
                    self.vigiar_rip()
                else:
                    self.mostrar_relatorio(["Salvo em: " + pasta] + ["  " + os.path.basename(f) for f in feitos] +
                                           ["Relat\u00f3rio: " + os.path.basename(rel), ""])
                self.abas.select(2)
                self.atualizar_barra()
                if rip:
                    messagebox.showinfo(TITULO, "Enviado para " + rip + "! %d arquivo(s) TIFF na pasta quente:\n%s\n\n"
                                                "A barra de baixo mostra quando o RIP pegar." % (len(feitos), pasta))
                else:
                    messagebox.showinfo(TITULO, "Pronto! %d arquivo(s) TIFF e o relat\u00f3rio foram salvos em:\n%s" % (
                        len(feitos), pasta))
            elif tipo == "cancelado":
                messagebox.showinfo(TITULO, "Cancelado. O arquivo que estava sendo gravado foi descartado.")
            elif tipo == "erro":
                messagebox.showerror(TITULO, "Erro ao salvar:\n%s\n\n%s" % (r, det[-1500:]))

        Trabalho(self.raiz, "Enviando para o RIP" if rip else "Salvando o encaixe", tarefa, fim)


def iniciar():
    raiz = tk.Tk()
    try:
        ttk.Style(raiz).theme_use("vista")      # visual do Windows no modo claro
    except tk.TclError:
        pass
    Aplicativo(raiz)
    raiz.mainloop()
