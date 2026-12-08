"""POST /api/v1/products/{id}/policy/expire (ADR 0013)."""

import pytest

from maud.modules.products.responses import PolicyResponse, ProductResponse
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


def test_policy_is_expired_once(
    api: ApiClient, product: ProductResponse, policy: PolicyResponse
) -> None:
    first = api.post(f"/products/{product.id}/policy/expire", {"reason": "fim"})
    again = api.post(
        f"/products/{product.id}/policy/expire", {"reason": "fim"}, idempotency_key="k-2"
    )

    assert (first.status_code, first.json()["status"]) == (200, "EXPIRED")
    assert (again.status_code, again.json()["code"]) == (422, "policy_already_expired")
