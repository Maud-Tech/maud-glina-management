from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest
from django.test import Client, override_settings
from django.utils import timezone

from maud.modules.products import readiness
from maud.modules.products.api import (
    CapitalMovementReadiness,
    PolicyReadiness,
    register_capital_movement_readiness,
    register_policy_readiness,
)
from maud.modules.products.features.change_product_status.handler import (
    ChangeProductStatusCommand,
)
from maud.modules.products.features.change_product_status.handler import (
    execute as change_status,
)
from maud.modules.products.features.create_product.handler import CreateProductCommand
from maud.modules.products.features.create_product.handler import execute as create_product
from maud.modules.products.features.expire_policy.handler import ExpirePolicyCommand
from maud.modules.products.features.expire_policy.handler import execute as expire_policy
from maud.modules.products.responses import MandateResponse, PolicyResponse, ProductResponse
from maud.modules.products.testing import TODAY

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("api_key")]
KEY = {"X-Api-Key": "chave-de-teste"}
URL = "/api/v1/products"


@pytest.fixture
def api_key() -> Any:
    with override_settings(MAUD_API_KEYS=["chave-de-teste"]):
        yield


@pytest.fixture
def ready() -> Iterator[None]:
    """Toda apólice com os pré-requisitos operacionais atendidos."""
    previous = readiness._reader
    previous_capital = readiness._capital_movement_reader
    register_policy_readiness(
        lambda policies, on: {
            policy.policy_id: PolicyReadiness(True, True, active_accounts=1) for policy in policies
        }
    )
    register_capital_movement_readiness(
        lambda policies: {pid: CapitalMovementReadiness(True, True) for pid, _ in policies}
    )
    yield
    readiness._reader = previous
    readiness._capital_movement_reader = previous_capital


@pytest.fixture
def active(
    actor: Any,
    product: ProductResponse,
    policy: PolicyResponse,
    published_mandate: MandateResponse,
) -> ProductResponse:
    return change_status(
        ChangeProductStatusCommand(actor_id=actor.id, product_id=product.id, status="ACTIVE")
    )


def test_read_api_needs_the_key(client: Client, active: ProductResponse) -> None:
    assert client.get(URL).status_code == 401


@pytest.mark.usefixtures("ready")
def test_active_product_accepts_operations(client: Client, active: ProductResponse) -> None:
    body = client.get(f"{URL}/{active.id}", headers=KEY).json()

    assert (body["code"], body["accepts_operations"], body["operation_blockers"]) == (
        "GLINA-USD-01",
        True,
        [],
    )
    assert (body["policy_number"], body["insurer_name"], body["mandate_version"]) == (
        "AP-0001",
        "Seguradora Exemplo",
        1,
    )
    assert body["as_of"] == TODAY.isoformat()
    assert body["active_accounts"] == 1
    assert body["pendencies"] == []


@pytest.mark.usefixtures("ready")
def test_inactive_and_expired_do_not_accept(
    client: Client, actor: Any, active: ProductResponse, policy: PolicyResponse
) -> None:
    change_status(
        ChangeProductStatusCommand(actor_id=actor.id, product_id=active.id, status="INACTIVE")
    )
    paused = client.get(f"{URL}/{active.id}", headers=KEY).json()
    expire_policy(ExpirePolicyCommand(actor_id=actor.id, policy_id=policy.id, reason="fim"))
    expired = client.get(f"{URL}/{active.id}", headers=KEY).json()

    assert (paused["accepts_operations"], paused["operation_blockers"]) == (
        False,
        ["product_not_active"],
    )
    assert expired["status"] == "EXPIRED"
    assert expired["operation_blockers"] == ["product_not_active", "policy_expired"]


@pytest.mark.usefixtures("ready")
def test_list_filters_by_acceptance_and_change_time(
    client: Client, actor: Any, active: ProductResponse, usd: Any
) -> None:
    before = timezone.now()  # updated_at é gravado pelo banco (auto_now), não pelo relógio fixo
    create_product(CreateProductCommand(actor_id=actor.id, code="NOVO-01", name="Novo"))

    accepting = client.get(URL, {"accepts_operations": "true"}, headers=KEY).json()["items"]
    changed = client.get(URL, {"updated_since": before.isoformat()}, headers=KEY).json()["items"]

    assert [row["code"] for row in accepting] == ["GLINA-USD-01"]
    assert [row["code"] for row in changed] == ["NOVO-01"]


def test_unknown_product_is_404(client: Client, active: ProductResponse) -> None:
    response = client.get(f"{URL}/{uuid4()}", headers=KEY)

    assert (response.status_code, response.json()["code"]) == (404, "product_not_found")


def test_list_is_paginated(client: Client, actor: Any, active: ProductResponse, usd: Any) -> None:
    create_product(CreateProductCommand(actor_id=actor.id, code="NOVO-01", name="Novo"))

    first = client.get(URL, {"limit": 1}, headers=KEY).json()
    second = client.get(URL, {"limit": 1, "offset": 1}, headers=KEY).json()

    assert first["count"] == 2
    assert [row["code"] for row in first["items"] + second["items"]] == ["GLINA-USD-01", "NOVO-01"]


def test_without_active_account_and_insurer_fee_the_policy_is_not_ready_to_sell(
    client: Client, active: ProductResponse
) -> None:
    body = client.get(f"{URL}/{active.id}", headers=KEY).json()

    assert body["accepts_operations"] is False
    assert body["operation_blockers"] == [
        "active_account_missing",
        "insurer_fee_missing",
        "capital_movement_account_missing",
        "cash_asset_missing",
    ]
    assert body["active_accounts"] == 0
    assert [item["code"] for item in body["pendencies"]] == [
        "policy_contract_missing",
        "insurer_fee_missing",
        "active_account_missing",
    ]


def test_list_brings_the_registration_fields_and_status(
    client: Client, actor: Any, usd: Any
) -> None:
    create_product(
        CreateProductCommand(
            actor_id=actor.id,
            code="202612000001",
            name="Glina USD Global",
            description="Carteira global.",
            base_currency="USD",
            launch_date=TODAY,
        )
    )

    body = client.get(URL, {"status": "DRAFT"}, headers=KEY).json()

    item = next(item for item in body["items"] if item["code"] == "202612000001")
    assert {
        key: item[key]
        for key in ("name", "status", "base_currency", "description", "launch_date", "closing_date")
    } == {
        "name": "Glina USD Global",
        "status": "DRAFT",
        "base_currency": "USD",
        "description": "Carteira global.",
        "launch_date": TODAY.isoformat(),
        "closing_date": None,
    }
    assert item["active_accounts"] == 0
    assert item["pendencies"] == []


@pytest.mark.usefixtures("ready")
def test_list_filters_exact_code_and_brings_mandate_policy_and_insurer(
    client: Client, active: ProductResponse, published_mandate: MandateResponse
) -> None:
    body = client.get(URL, {"code": active.code}, headers=KEY).json()

    assert body["count"] == 1
    [item] = body["items"]
    assert item["code"] == active.code
    assert item["mandate_id"] == str(published_mandate.id)
    assert item["liquidity_days"] == published_mandate.liquidity_days
    assert item["eligible_asset_classes"] == published_mandate.eligible_asset_classes
    assert item["policy_number"] == "AP-0001"
    assert item["insurer_name"] == "Seguradora Exemplo"
