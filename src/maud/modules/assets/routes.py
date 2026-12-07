"""Ponto de entrada HTTP do módulo assets."""

from maud.modules.assets.features.list_asset_prices import endpoint as list_asset_prices_endpoint
from maud.modules.assets.router import router

__all__ = ["list_asset_prices_endpoint", "router"]
