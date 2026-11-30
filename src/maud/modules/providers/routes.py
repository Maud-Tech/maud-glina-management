"""Ponto de entrada HTTP do módulo providers (usado só por config/api.py).

Ainda sem rotas: a escrita é pela tela (ADR 0010).
"""

from maud.modules.providers.router import router

__all__ = ["router"]
