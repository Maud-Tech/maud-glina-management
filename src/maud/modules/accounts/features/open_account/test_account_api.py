"""Contas, custos e vínculos pela API: mesmas regras da tela (ADR 0013)."""

from typing import Any

import pytest

from maud.modules.accounts.conftest import provider
from maud.modules.accounts.models import AccountChange, PolicyAccount
from maud.modules.accounts.responses import AccountResponse, FeeScheduleResponse
from maud.modules.accounts.testing import TODAY
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db

FEE: dict[str, Any] = {
    "effective_from": TODAY.isoformat(),
    "minimum_amount": "500.00",
    "variable_rate_pct": "0.080000",
}


def test_account_is_opened_in_draft_with_api_as_author(
    api: ApiClient, policy: Any, custodian: Any
) -> None:
    body = {
        "custodian_id": str(custodian.id),
        "external_id": "CUST-API-1",
        "effective_from": TODAY.isoformat(),
    }

    response = api.post(f"/policies/{policy.id}/accounts", body)

    assert response.status_code == 201
    data = response.json()
    assert (data["status"], data["currency"], data["external_id"]) == ("DRAFT", "USD", "CUST-API-1")
    change = AccountChange.objects.get(object_id=data["id"], action="CREATED")
    assert change.changed_by is not None
    assert change.changed_by.username == "api-test-writer"


def test_account_with_broker_executing_without_broker_is_refused(
    api: ApiClient, policy: Any, custodian: Any
) -> None:
    body = {
        "custodian_id": str(custodian.id),
        "external_id": "CUST-API-1",
        "effective_from": TODAY.isoformat(),
        "executed_by": "BROKER",
    }

    response = api.post(f"/policies/{policy.id}/accounts", body)

    assert response.status_code == 422
    assert not PolicyAccount.objects.exists()


def test_custodian_fee_then_activation(api: ApiClient, account: AccountResponse) -> None:
    fee = api.post("/fee-schedules", {**FEE, "account_id": str(account.id)}, idempotency_key="k-1")
    active = api.post(f"/accounts/{account.id}/status", {"status": "ACTIVE"}, idempotency_key="k-2")

    assert (fee.status_code, fee.json()["version"]) == (201, 1)
    assert fee.json()["variable_rate_pct"] == "0.080000"
    assert (active.status_code, active.json()["status"]) == (200, "ACTIVE")


def test_activation_without_custodian_fee_is_refused(
    api: ApiClient, account: AccountResponse
) -> None:
    response = api.post(f"/accounts/{account.id}/status", {"status": "ACTIVE"})

    assert response.status_code == 422


def test_fee_with_two_owners_is_refused(
    api: ApiClient, policy: Any, account: AccountResponse
) -> None:
    body = {**FEE, "account_id": str(account.id), "policy_id": str(policy.id)}

    response = api.post("/fee-schedules", body)

    assert (response.status_code, response.json()["code"]) == (422, "fee_owner_required")


def test_patch_changes_only_what_was_sent(api: ApiClient, account: AccountResponse) -> None:
    response = api.patch(f"/accounts/{account.id}", {"notes": "conta principal"})

    assert response.status_code == 200
    assert response.json()["notes"] == "conta principal"
    assert response.json()["external_id"] == account.external_id


def test_provider_is_linked_and_unlinked_with_exit_date(
    api: ApiClient, policy: Any, custodian_fee: FeeScheduleResponse
) -> None:
    manager = provider("Gestora Alfa", "ASSET_MANAGER")
    linked = api.post(
        "/service-links",
        {"provider_id": str(manager.id), "role": "ASSET_MANAGER", "policy_id": str(policy.id)},
        idempotency_key="k-1",
    )
    ended = api.post(
        f"/service-links/{linked.json()['id']}/unlink",
        {"exit_date": TODAY.isoformat()},
        idempotency_key="k-2",
    )

    assert (linked.status_code, linked.json()["provider_name"]) == (201, "Gestora Alfa")
    assert (ended.status_code, ended.json()["exit_date"]) == (200, TODAY.isoformat())
