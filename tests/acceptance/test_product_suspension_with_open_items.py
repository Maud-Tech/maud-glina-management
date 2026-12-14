"""Inativar pela API com posição e operação em aberto no passivo: 409 citando tudo (ADR 0015)."""

from decimal import Decimal
from typing import Any

import pytest

from maud.modules.products.api import ProductOpenItems
from maud.modules.products.conftest import (  # noqa: F401  (fixtures do cadastro de produto)
    actor,
    clock,
    draft,
    insurer,
    policy,
    product,
    published_mandate,
    usd,
)
from maud.modules.products.responses import MandateResponse, PolicyResponse, ProductResponse
from maud.modules.products.testing import FakeOpenItemsReader
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


def test_partner_cannot_suspend_product_with_open_items(
    api: ApiClient,
    product: ProductResponse,  # noqa: F811
    policy: PolicyResponse,  # noqa: F811
    published_mandate: MandateResponse,  # noqa: F811
    shareholder_open_items: FakeOpenItemsReader,
) -> None:
    assert (
        api.post(
            f"/products/{product.id}/status", {"status": "ACTIVE"}, idempotency_key="activate"
        ).status_code
        == 200
    )
    shareholder_open_items.items[product.code] = ProductOpenItems(
        2, 3, Decimal("150"), Decimal("700")
    )

    response = api.post(
        f"/products/{product.id}/status", {"status": "INACTIVE"}, idempotency_key="suspend"
    )

    assert response.status_code == 409
    body: dict[str, Any] = response.json()
    assert body["code"] == "product_has_open_items"
    assert body["open_items"] == ["pending_operations", "customer_positions", "glina_inventory"]
    assert "2 operações aguardando liquidação" in body["message"]
    assert "3 clientes com posição" in body["message"]
    assert "estoque da Glina" in body["message"]
