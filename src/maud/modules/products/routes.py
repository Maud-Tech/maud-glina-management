"""Ponto de entrada HTTP do módulo products (usado só por config/api.py).

Importar o endpoint de uma slice registra a rota dela no router do módulo.
Só leitura: GET /products e GET /products/{id}. A escrita é pela tela (ADR 0010).
"""

from maud.modules.products.features.get_policy_price.endpoint import router as policy_price_router
from maud.modules.products.features.list_policy_prices.endpoint import (
    router as policy_prices_router,
)
from maud.modules.products.features.list_products import endpoint as _list_products  # noqa: F401
from maud.modules.products.router import router

__all__ = ["policy_price_router", "policy_prices_router", "router"]
