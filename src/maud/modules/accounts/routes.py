"""Ponto de entrada HTTP do módulo accounts (usado só por config/api.py).

Ainda sem rotas: a escrita é pela tela (ADR 0010).
"""

from maud.modules.accounts.router import router

__all__ = ["router"]
