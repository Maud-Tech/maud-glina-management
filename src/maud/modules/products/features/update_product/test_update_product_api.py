"""PATCH /api/v1/products/{id}: só o que veio muda (ADR 0013)."""

from typing import Any
from uuid import uuid4

import pytest

from maud.modules.products.responses import ProductResponse
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


def test_only_the_fields_sent_change(api: ApiClient, product: ProductResponse) -> None:
    response = api.patch(f"/products/{product.id}", {"name": "Glina USD Novo"})

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Glina USD Novo"
    assert data["code"] == product.code


def test_unknown_product_is_404(api: ApiClient, usd: Any) -> None:
    response = api.patch(f"/products/{uuid4()}", {"name": "Nada"})

    assert (response.status_code, response.json()["code"]) == (404, "product_not_found")
