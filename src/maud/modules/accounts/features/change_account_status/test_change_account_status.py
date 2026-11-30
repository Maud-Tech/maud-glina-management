from typing import Any

import pytest

from maud.modules.accounts.features.change_account_status.handler import (
    ChangeAccountStatusCommand,
    execute,
)
from maud.modules.accounts.models import AccountChange
from maud.modules.accounts.responses import AccountResponse, FeeScheduleResponse
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db


def change(actor: Any, account: AccountResponse, status: str, reason: str = "") -> Any:
    return execute(
        ChangeAccountStatusCommand(
            actor_id=actor.id, account_id=account.id, status=status, reason=reason
        )
    )


def test_activation_requires_custodian_fee_in_force(actor: Any, account: AccountResponse) -> None:
    with pytest.raises(DomainError) as error:
        change(actor, account, "ACTIVE")

    assert error.value.code == "account_activation_requires_custodian_fee"


def test_activation_with_fee_records_status_and_reason(
    actor: Any, account: AccountResponse, custodian_fee: FeeScheduleResponse
) -> None:
    active = change(actor, account, "ACTIVE", reason="contrato assinado")

    assert active.status == "ACTIVE"
    row = AccountChange.objects.get(action="STATUS_CHANGED")
    assert (row.changes, row.reason) == ({"status": ["DRAFT", "ACTIVE"]}, "contrato assinado")


def test_expired_policy_blocks_activation(
    actor: Any, policy: Any, account: AccountResponse, custodian_fee: FeeScheduleResponse
) -> None:
    policy.status = "EXPIRED"
    policy.save()

    with pytest.raises(DomainError) as error:
        change(actor, account, "ACTIVE")

    assert error.value.code == "account_policy_not_active"


def test_closed_is_final(actor: Any, account: AccountResponse) -> None:
    change(actor, account, "CLOSED")

    with pytest.raises(DomainError) as error:
        change(actor, account, "ACTIVE")

    assert error.value.code == "account_status_change_not_allowed"
