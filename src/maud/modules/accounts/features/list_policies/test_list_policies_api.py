from collections.abc import Iterator
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from django.test import Client, override_settings

from maud.modules.accounts.domain.fees import FeeTerms
from maud.modules.accounts.features.change_account_status.handler import (
    ChangeAccountStatusCommand,
)
from maud.modules.accounts.features.change_account_status.handler import (
    execute as change_account_status,
)
from maud.modules.accounts.features.create_fee_schedule.handler import (
    CreateFeeScheduleCommand,
)
from maud.modules.accounts.features.create_fee_schedule.handler import (
    execute as create_fee,
)
from maud.modules.accounts.responses import AccountResponse, FeeScheduleResponse
from maud.modules.accounts.testing import TODAY

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("api_key")]
KEY = {"X-Api-Key": "chave-de-teste"}
URL = "/api/v1/policies"


@pytest.fixture
def api_key() -> Iterator[None]:
    with override_settings(MAUD_API_KEYS=["chave-de-teste"]):
        yield


def codes(body: dict[str, Any]) -> list[str]:
    return [pendency["code"] for pendency in body["pendencies"]]


def test_policies_need_the_key(client: Client, policy: Any) -> None:
    assert client.get(URL).status_code == 401


def test_policy_shows_product_currency_situation_and_pendencies(
    client: Client, policy: Any, account: AccountResponse
) -> None:
    body = client.get(f"{URL}/{policy.id}", headers=KEY).json()

    assert (body["policy_number"], body["status"], body["currency"]) == (
        "AP-0001",
        "ACTIVE",
        "USD",
    )
    assert body["product"]["code"] == "GLINA-USD-01"
    assert body["insurer"]["name"] == "Seguradora Exemplo"
    assert (body["accepts_operations"], body["operation_blockers"]) == (
        False,
        [
            "mandate_not_in_force",
            "active_account_missing",
            "insurer_fee_missing",
            "capital_movement_account_missing",
            "cash_asset_missing",
        ],
    )
    assert codes(body) == [
        "policy_contract_missing",
        "mandate_not_in_force",
        "insurer_fee_missing",
        "active_account_missing",
        "account_in_draft",
    ]
    assert body["active_accounts"] == 0
    assert "fee" not in str(body.keys())


def test_pendencies_go_away_as_the_registration_is_completed(
    client: Client,
    actor: Any,
    policy: Any,
    account: AccountResponse,
    custodian_fee: FeeScheduleResponse,
) -> None:
    create_fee(
        CreateFeeScheduleCommand(
            actor_id=actor.id,
            policy_id=policy.id,
            effective_from=TODAY,
            terms=FeeTerms(variable_rate_pct=Decimal("0.5")),
        )
    )
    change_account_status(
        ChangeAccountStatusCommand(actor_id=actor.id, account_id=account.id, status="ACTIVE")
    )

    body = client.get(f"{URL}/{policy.id}", headers=KEY).json()

    assert codes(body) == ["policy_contract_missing", "mandate_not_in_force"]
    assert body["active_accounts"] == 1


def test_list_brings_only_active_policies_by_default(client: Client, policy: Any) -> None:
    active = client.get(URL, headers=KEY).json()["items"]
    policy.status = "EXPIRED"
    policy.save(update_fields=["status"])
    after = client.get(URL, headers=KEY).json()
    expired = client.get(URL, {"status": "EXPIRED"}, headers=KEY).json()["items"]

    assert [row["policy_number"] for row in active] == ["AP-0001"]
    assert after == {"items": [], "count": 0}
    assert [(row["policy_number"], row["pendencies"]) for row in expired] == [("AP-0001", [])]


def test_unknown_policy_is_404_and_nothing_is_written(client: Client, policy: Any) -> None:
    missing = client.get(f"{URL}/{uuid4()}", headers=KEY)
    write = client.post(URL, {}, headers=KEY)

    assert (missing.status_code, missing.json()["code"]) == (404, "policy_not_found")
    assert write.status_code == 405


def test_active_account_and_zero_insurer_fee_clear_the_operation_blockers(
    client: Client,
    actor: Any,
    policy: Any,
    account: AccountResponse,
    custodian_fee: FeeScheduleResponse,
) -> None:
    create_fee(
        CreateFeeScheduleCommand(
            actor_id=actor.id,
            policy_id=policy.id,
            effective_from=TODAY,
            terms=FeeTerms(variable_rate_pct=Decimal("0")),  # zerado vale
        )
    )
    change_account_status(
        ChangeAccountStatusCommand(actor_id=actor.id, account_id=account.id, status="ACTIVE")
    )

    body = client.get(f"{URL}/{policy.id}", headers=KEY).json()

    assert body["operation_blockers"] == [
        "mandate_not_in_force",
        "capital_movement_account_missing",
        "cash_asset_missing",
    ]
