"""Ponto de entrada HTTP do módulo products (usado só por config/api.py).

Importar o endpoint de uma slice registra a rota dela no router do módulo.
Leitura: GET /products e GET /products/{id}. Escrita (ADR 0013): produto, apólice e regulamento,
pelas mesmas slices da tela.
"""

from maud.modules.products.features.change_product_status import endpoint as _status  # noqa: F401
from maud.modules.products.features.create_product import endpoint as _create  # noqa: F401
from maud.modules.products.features.expire_policy import endpoint as _expire  # noqa: F401
from maud.modules.products.features.get_policy_price.endpoint import router as policy_price_router
from maud.modules.products.features.list_daily_policy_prices.endpoint import (
    router as daily_policy_prices_router,
)
from maud.modules.products.features.list_policy_prices.endpoint import (
    router as policy_prices_router,
)
from maud.modules.products.features.list_products import endpoint as _list_products  # noqa: F401
from maud.modules.products.features.publish_mandate import endpoint as _publish  # noqa: F401
from maud.modules.products.features.register_policy import endpoint as _policy  # noqa: F401
from maud.modules.products.features.start_mandate_draft import endpoint as _draft  # noqa: F401
from maud.modules.products.features.update_mandate_draft import endpoint as _terms  # noqa: F401
from maud.modules.products.features.update_policy import endpoint as _update_policy  # noqa: F401
from maud.modules.products.features.update_product import endpoint as _update  # noqa: F401
from maud.modules.products.router import router

__all__ = [
    "daily_policy_prices_router",
    "policy_price_router",
    "policy_prices_router",
    "router",
]
