"""POST /api/v1/products/{id}/policy (ADR 0013)."""

from typing import Any

import pytest

from maud.modules.products.responses import ProductResponse
from maud.modules.products.testing import TODAY
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


def test_policy_is_registered_in_product_currency_with_location(
    api: ApiClient, product: ProductResponse, insurer: Any
) -> None:
    body = {
        "policy_number": "AP-0002",
        "insurer_entity_id": str(insurer.id),
        "effective_from": TODAY.isoformat(),
    }

    response = api.post(f"/products/{product.id}/policy", body)

    assert response.status_code == 201
    data = response.json()
    assert (data["policy_number"], data["currency"], data["status"]) == ("AP-0002", "USD", "ACTIVE")
    assert response.headers["Location"] == f"/api/v1/policies/{data['id']}"


def test_person_as_insurer_is_refused_with_422(
    api: ApiClient, product: ProductResponse, person: Any
) -> None:
    body = {
        "policy_number": "AP-0002",
        "insurer_entity_id": str(person.id),
        "effective_from": TODAY.isoformat(),
    }

    response = api.post(f"/products/{product.id}/policy", body)

    assert (response.status_code, response.json()["code"]) == (422, "insurer_must_be_company")
