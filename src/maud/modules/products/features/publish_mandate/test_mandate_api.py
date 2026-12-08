"""Regulamento pela API: abrir rascunho, gravar termos e limites, publicar (ADR 0013)."""

from typing import Any
from uuid import uuid4

import pytest

from maud.modules.products.responses import ProductResponse
from maud.modules.products.testing import TODAY
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db

TERMS: dict[str, Any] = {
    "risk_level": 2,
    "target_return_spread_pct": "2.0000",
    "liquidity_days": 30,
    "max_average_term_years": "3.50",
    "eligible_asset_classes": ["EQUITY", "FIXED_INCOME"],
    "min_initial_amount": "10000.00",
    "subscription_settlement_days": 2,
    "redemption_settlement_days": 5,
}
LIMITS = [{"dimension": "ASSET_CLASS", "target": "EQUITY", "min_pct": "0", "max_pct": "20"}]


def test_mandate_is_drafted_filled_and_published(api: ApiClient, product: ProductResponse) -> None:
    draft = api.post(f"/products/{product.id}/mandates", {}, idempotency_key="k-1")
    mandate_id = draft.json()["id"]
    filled = api.put(
        f"/products/{product.id}/mandates/{mandate_id}",
        {"terms": TERMS, "limits": LIMITS},
        idempotency_key="k-2",
    )
    published = api.post(
        f"/products/{product.id}/mandates/{mandate_id}/publish",
        {"effective_from": TODAY.isoformat()},
        idempotency_key="k-3",
    )

    assert (draft.status_code, draft.json()["state"], draft.json()["version"]) == (201, "DRAFT", 1)
    assert filled.status_code == 200
    assert filled.json()["exposure_limits"][0]["max_pct"] == "20.00"
    assert (published.status_code, published.json()["state"]) == (200, "PUBLISHED")


def test_second_draft_is_refused_with_409(api: ApiClient, product: ProductResponse) -> None:
    api.post(f"/products/{product.id}/mandates", {}, idempotency_key="k-1")

    response = api.post(f"/products/{product.id}/mandates", {}, idempotency_key="k-2")

    assert response.status_code == 409


def test_mandate_of_another_product_is_404(api: ApiClient, product: ProductResponse) -> None:
    draft = api.post(f"/products/{product.id}/mandates", {}, idempotency_key="k-1").json()

    response = api.put(f"/products/{uuid4()}/mandates/{draft['id']}", {"terms": TERMS})

    assert (response.status_code, response.json()["code"]) == (404, "mandate_not_found")


def test_mandate_out_of_rule_is_refused_like_the_screen(
    api: ApiClient, product: ProductResponse
) -> None:
    draft = api.post(f"/products/{product.id}/mandates", {}, idempotency_key="k-1").json()

    response = api.put(
        f"/products/{product.id}/mandates/{draft['id']}",
        {"terms": {**TERMS, "risk_level": 99}},
        idempotency_key="k-2",
    )

    assert (response.status_code, response.json()["code"]) == (422, "mandate_risk_level_invalid")
