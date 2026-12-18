# -*- coding: utf-8 -*-
"""FilaMaker - encaixe de moldes. Abre a tela principal."""
import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from encaixe.tela import iniciar
    iniciar()
