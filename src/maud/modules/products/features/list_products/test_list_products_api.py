from typing import Any
from uuid import uuid4

import pytest
from django.test import Client, override_settings
from django.utils import timezone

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
