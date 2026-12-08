"""POST /api/v1/products/{id}/status: mesmas regras da tela (ADR 0013)."""

import pytest

from maud.modules.products.responses import MandateResponse, PolicyResponse, ProductResponse
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


def test_product_with_policy_and_published_mandate_is_activated(
    api: ApiClient,
    product: ProductResponse,
    policy: PolicyResponse,
    published_mandate: MandateResponse,
) -> None:
    response = api.post(f"/products/{product.id}/status", {"status": "ACTIVE"})

    assert response.status_code == 200
    assert response.json()["status"] == "ACTIVE"


def test_activation_without_mandate_is_refused_like_the_screen(
    api: ApiClient, product: ProductResponse, policy: PolicyResponse
) -> None:
    response = api.post(f"/products/{product.id}/status", {"status": "ACTIVE"})

    assert response.status_code == 422
    assert response.json()["code"].startswith("product_")
