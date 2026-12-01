"""Ponto de entrada HTTP do módulo accounts (usado só por config/api.py).

Importar o endpoint de uma slice registra a rota dela no router do módulo.
Só leitura: GET /policies e GET /policies/{id}. A escrita é pela tela (ADR 0010).
"""

from maud.modules.accounts.features.list_policies import endpoint as _list_policies  # noqa: F401
from maud.modules.accounts.router import router

__all__ = ["router"]
