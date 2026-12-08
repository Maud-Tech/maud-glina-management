"""Criação completa numa chamada: tudo entra, ou nada (ADR 0013)."""

from typing import Any

import pytest
from django.apps import apps

from maud.modules.onboarding.conftest import TODAY
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db

FEE: dict[str, Any] = {"effective_from": TODAY.isoformat(), "variable_rate_pct": "0.080000"}


def setup_body(insurer: Any, custodian: Any, **changes: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "product": {"code": "GLINA-USD-01", "name": "Glina Dólar"},
        "policy": {
            "policy_number": "AP-0001",
            "insurer_entity_id": str(insurer.id),
            "effective_from": TODAY.isoformat(),
            "insurer_fee": FEE,
        },
        "mandate": {
            "terms": {
                "risk_level": 2,
                "target_return_spread_pct": "2.0000",
                "liquidity_days": 30,
                "max_average_term_years": "3.50",
                "eligible_asset_classes": ["EQUITY", "FIXED_INCOME"],
                "min_initial_amount": "10000.00",
                "subscription_settlement_days": 2,
                "redemption_settlement_days": 5,
            },
            "limits": [
                {"dimension": "ASSET_CLASS", "target": "EQUITY", "min_pct": "0", "max_pct": "20"}
            ],
            "publish_from": TODAY.isoformat(),
        },
        "accounts": [
            {
                "custodian_id": str(custodian.id),
                "external_id": "CUST-001",
                "effective_from": TODAY.isoformat(),
                "custodian_fee": FEE,
                "activate": True,
            }
        ],
        "activate": True,
    }
    body.update(changes)
    return body


def count(model: str) -> int:
    app = "accounts" if model in {"PolicyAccount", "FeeSchedule"} else "products"
    return int(apps.get_model(app, model).objects.count())


def test_everything_is_created_and_active_in_one_call(
    api: ApiClient, usd: Any, insurer: Any, custodian: Any
) -> None:
    response = api.post("/product-setups", setup_body(insurer, custodian))

    assert response.status_code == 201, response.json()
    data = response.json()
    assert response["Location"] == f"/api/v1/products/{data['product']['id']}"
    assert data["product"]["status"] == "ACTIVE"
    assert data["policy"]["status"] == "ACTIVE"
    assert data["insurer_fee"]["policy_id"] == data["policy"]["id"]
    assert data["mandate"]["state"] == "PUBLISHED"
    account = data["accounts"][0]
    assert account["account"]["status"] == "ACTIVE"
    assert account["custodian_fee"]["account_id"] == account["account"]["id"]


def test_history_names_the_api_client(
    api: ApiClient, usd: Any, insurer: Any, custodian: Any
) -> None:
    data = api.post("/product-setups", setup_body(insurer, custodian)).json()

    change = apps.get_model("products", "ProductChange").objects.filter(
        object_id=data["product"]["id"], action="CREATED"
    )
    assert change.get().changed_by.username == "api-test-writer"


def test_minimal_setup_stays_in_draft(
    api: ApiClient, usd: Any, insurer: Any, custodian: Any
) -> None:
    body = setup_body(insurer, custodian, mandate=None, accounts=[], activate=False)
    body["policy"].pop("insurer_fee")

    response = api.post("/product-setups", body)

    assert response.status_code == 201
    data = response.json()
    assert (data["product"]["status"], data["mandate"], data["insurer_fee"]) == (
        "DRAFT",
        None,
        None,
    )


def test_failure_in_a_later_part_saves_nothing_and_says_which_part(
    api: ApiClient, usd: Any, insurer: Any, custodian: Any
) -> None:
    body = setup_body(insurer, custodian)
    body["accounts"][0].pop("custodian_fee")  # ativar a conta exige custo do custodiante

    response = api.post("/product-setups", body)

    assert response.status_code == 422
    assert response.json()["message"].startswith("ativação da conta 1 (CUST-001):")
    assert (count("Product"), count("Policy"), count("Mandate"), count("PolicyAccount")) == (
        0,
        0,
        0,
        0,
    )


def test_activating_without_published_mandate_is_refused(
    api: ApiClient, usd: Any, insurer: Any, custodian: Any
) -> None:
    body = setup_body(insurer, custodian)
    body["mandate"]["publish_from"] = None

    response = api.post("/product-setups", body)

    assert (response.status_code, response.json()["code"]) == (
        422,
        "product_activation_requires_published_mandate",
    )
    assert count("Product") == 0


def test_repeating_the_call_returns_the_same_setup(
    api: ApiClient, usd: Any, insurer: Any, custodian: Any
) -> None:
    body = setup_body(insurer, custodian)

    first = api.post("/product-setups", body)
    again = api.post("/product-setups", body)

    assert (first.status_code, again.status_code) == (201, 201)
    assert again.json() == first.json()
    assert count("Product") == 1


def test_dry_run_checks_everything_and_saves_nothing(
    api: ApiClient, usd: Any, insurer: Any, custodian: Any
) -> None:
    response = api.post("/product-setups?dry_run=true", setup_body(insurer, custodian))

    assert response.status_code == 200
    assert response.json()["product"]["status"] == "ACTIVE"
    assert (count("Product"), count("FeeSchedule")) == (0, 0)


def test_part_with_wrong_shape_is_a_400_with_the_field(
    api: ApiClient, usd: Any, insurer: Any, custodian: Any
) -> None:
    body = setup_body(insurer, custodian)
    del body["policy"]["policy_number"]

    response = api.post("/product-setups", body)

    assert response.status_code == 400
    assert response.json()["fields"][0]["field"] == "policy.policy_number"
