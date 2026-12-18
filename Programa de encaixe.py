# -*- coding: utf-8 -*-
"""Programa de encaixe de moldes - abre a tela principal."""
import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from encaixe.tela import iniciar
    iniciar()
