# -*- coding: utf-8 -*-
"""Aparencia clara ou escura. Claro usa o visual normal do Windows; escuro usa o tema "clam"
com as cores trocadas (o visual do Windows nao deixa mudar as cores)."""
from tkinter import ttk

CLARO = {
    "escuro": False,
    "fundo": None, "texto": "#000000", "campo": "#ffffff",
    "titulo": "#1d3557", "dica": "#666666", "aviso": "#b00020", "zero": "#999999",
    "regua": "#e8e8e8", "regua_traco": "#555555", "regua_num": "#333333", "regua_borda": "#999999",
    "previa": "#6b6b6b", "sombra": "#4a4a4a", "borda": "#222222", "vazio_txt": "#888888",
    "faixa": "#fff4d6", "faixa_txt": "#5a4200", "icone": (29, 53, 87, 255),
}

ESCURO = {
    "escuro": True,
    "fundo": "#202124", "texto": "#e8eaed", "campo": "#2d2e31", "botao": "#3a3b3f", "botao_ativo": "#4a4c51",
    "borda_ttk": "#4a4c51", "selecao": "#2f5d8a",
    "titulo": "#8ab4f8", "dica": "#a0a4aa", "aviso": "#ff7b7b", "zero": "#6f7378",
    "regua": "#2d2e31", "regua_traco": "#9aa0a6", "regua_num": "#c8ccd0", "regua_borda": "#5f6368",
    "previa": "#3c3d40", "sombra": "#151515", "borda": "#000000", "vazio_txt": "#888888",
    "faixa": "#4a3f1a", "faixa_txt": "#ffe08a", "icone": (138, 180, 248, 255),
}


def aplicar(raiz, escuro, tema_claro):
    """Troca o tema do ttk e devolve as cores para os widgets que o programa pinta sozinho."""
    est = ttk.Style(raiz)
    c = ESCURO if escuro else CLARO
    if escuro:
        est.theme_use("clam")
        f, t, cp, b, ba, bd, sel = (c["fundo"], c["texto"], c["campo"], c["botao"], c["botao_ativo"],
                                    c["borda_ttk"], c["selecao"])
        est.configure(".", background=f, foreground=t, fieldbackground=cp, bordercolor=bd,
                      darkcolor=f, lightcolor=f, troughcolor=cp, selectbackground=sel,
                      selectforeground="#ffffff", insertcolor=t, arrowcolor=t)
        est.map(".", foreground=[("disabled", "#6f7378")], background=[("disabled", f)])
        est.configure("TButton", background=b, bordercolor=bd, lightcolor=b, darkcolor=b)
        est.map("TButton", background=[("disabled", f), ("pressed", sel), ("active", ba)],
                foreground=[("disabled", "#6f7378")])
        for w in ("TEntry", "TSpinbox", "TCombobox"):
            est.configure(w, fieldbackground=cp, foreground=t, insertcolor=t, arrowcolor=t, background=b)
            est.map(w, fieldbackground=[("readonly", cp), ("disabled", f)], foreground=[("disabled", "#6f7378")])
        est.configure("Treeview", background=cp, fieldbackground=cp, foreground=t, bordercolor=bd)
        est.map("Treeview", background=[("selected", sel)], foreground=[("selected", "#ffffff")])
        est.configure("Treeview.Heading", background=b, foreground=t, bordercolor=bd, lightcolor=b, darkcolor=b)
        est.map("Treeview.Heading", background=[("active", ba)])
        est.configure("TNotebook", background=f, bordercolor=bd)
        est.configure("TNotebook.Tab", background=b, foreground=t, bordercolor=bd, lightcolor=b)
        est.map("TNotebook.Tab", background=[("selected", f)], lightcolor=[("selected", f)])
        for w in ("TCheckbutton", "TRadiobutton"):
            est.configure(w, indicatorbackground=cp, indicatorforeground=t, background=f, foreground=t)
            est.map(w, background=[("active", f)], indicatorbackground=[("disabled", f), ("pressed", b)])
        est.configure("TLabelframe", background=f, bordercolor=bd)
        est.configure("TLabelframe.Label", background=f, foreground=t)
        est.configure("TScrollbar", background=b, troughcolor=f, bordercolor=bd, arrowcolor=t)
        est.map("TScrollbar", background=[("active", ba)])
        est.configure("TProgressbar", background=sel, troughcolor=cp)
        est.configure("Sash", background=f)
        raiz.option_add("*TCombobox*Listbox.background", cp)
        raiz.option_add("*TCombobox*Listbox.foreground", t)
        raiz.option_add("*TCombobox*Listbox.selectBackground", sel)
        raiz.configure(background=f)
    else:
        try:
            est.theme_use(tema_claro)
        except Exception:
            pass
        raiz.option_add("*TCombobox*Listbox.background", "#ffffff")
        raiz.option_add("*TCombobox*Listbox.foreground", "#000000")
        raiz.option_add("*TCombobox*Listbox.selectBackground", "#0078d7")
        try:
            raiz.configure(background=est.lookup(".", "background") or "SystemButtonFace")
        except Exception:
            pass
    est.configure("Titulo.TLabel", font=("Segoe UI", 13, "bold"), foreground=c["titulo"])
    est.configure("Passo.TLabelframe.Label", font=("Segoe UI", 9, "bold"), foreground=c["titulo"])
    est.configure("Barra.TButton", padding=(8, 5))
    est.configure("Principal.TButton", font=("Segoe UI", 10, "bold"), padding=(12, 5))
    est.configure("Dica.TLabel", foreground=c["dica"])
    est.configure("Aviso.TLabel", foreground=c["aviso"])
    est.configure("Info.TLabel", font=("Segoe UI", 10, "bold"))
    return c
