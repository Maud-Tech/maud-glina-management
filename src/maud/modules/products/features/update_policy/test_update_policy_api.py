"""PATCH /api/v1/products/{id}/policy (ADR 0013)."""

from datetime import timedelta

import pytest

from maud.modules.products.responses import PolicyResponse, ProductResponse
from maud.modules.products.testing import TODAY
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


def test_validity_is_extended_and_the_rest_is_kept(
    api: ApiClient, product: ProductResponse, policy: PolicyResponse
) -> None:
    until = TODAY + timedelta(days=730)

    response = api.patch(f"/products/{product.id}/policy", {"effective_until": until.isoformat()})

    assert response.status_code == 200
    data = response.json()
    assert data["effective_until"] == until.isoformat()
    assert data["policy_number"] == policy.policy_number


def test_product_without_policy_is_404(api: ApiClient, product: ProductResponse) -> None:
    response = api.patch(f"/products/{product.id}/policy", {"policy_number": "AP-9"})

    assert (response.status_code, response.json()["code"]) == (404, "policy_not_found")
