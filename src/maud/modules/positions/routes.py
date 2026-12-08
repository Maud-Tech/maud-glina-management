"""Rotas públicas de leitura das posições das apólices."""

from maud.modules.positions.features.list_policy_positions import endpoint as _endpoint  # noqa: F401
from maud.modules.positions.router import router

__all__ = ["router"]
