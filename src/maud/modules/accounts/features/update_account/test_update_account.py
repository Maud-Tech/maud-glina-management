from dataclasses import replace
from typing import Any

import pytest
from django.apps import apps

from maud.modules.accounts.features.change_account_status.handler import (
    ChangeAccountStatusCommand,
)
from maud.modules.accounts.features.change_account_status.handler import (
    execute as change_status,
)
from maud.modules.accounts.features.update_account.handler import UpdateAccountCommand, execute
from maud.modules.accounts.models import AccountChange
from maud.modules.accounts.responses import AccountResponse, FeeScheduleResponse
from maud.modules.accounts.testing import ACCOUNT_TERMS
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db


def update(actor: Any, account: AccountResponse, custodian: Any, **changes: Any) -> Any:
    return execute(
        UpdateAccountCommand(
            actor_id=actor.id,
            account_id=account.id,
            custodian_id=custodian.id,
            terms=replace(ACCOUNT_TERMS, **changes),
            reason="ajuste",
        )
    )


def test_only_what_changed_goes_to_history(
    actor: Any, account: AccountResponse, custodian: Any
) -> None:
    updated = update(actor, account, custodian, order_channel="PORTAL", cash_account_id="CASH-9")

    assert updated.order_channel == "PORTAL"
    change = AccountChange.objects.get(action="UPDATED")
    assert change.changes == {
        "order_channel": ["SWIFT", "PORTAL"],
        "cash_account_id": ["", "CASH-9"],
    }
    assert change.reason == "ajuste"


def test_account_number_locks_after_draft(
    actor: Any, account: AccountResponse, custodian: Any, custodian_fee: FeeScheduleResponse
) -> None:
    change_status(
        ChangeAccountStatusCommand(actor_id=actor.id, account_id=account.id, status="ACTIVE")
    )

    with pytest.raises(DomainError) as error:
        update(actor, account, custodian, external_id="CUST-999")

    assert error.value.code == "account_identity_locked"
    apps.get_model("entities", "Currency").objects.create(code="EUR", name="Euro", symbol="€")
    with pytest.raises(DomainError) as error:
        execute(
            UpdateAccountCommand(
                actor_id=actor.id,
                account_id=account.id,
                custodian_id=custodian.id,
                terms=ACCOUNT_TERMS,
                currency="EUR",
            )
        )
    assert error.value.code == "account_identity_locked"


def test_closed_account_does_not_change(
    actor: Any, account: AccountResponse, custodian: Any
) -> None:
    change_status(
        ChangeAccountStatusCommand(actor_id=actor.id, account_id=account.id, status="CLOSED")
    )

    with pytest.raises(DomainError) as error:
        update(actor, account, custodian, notes="tarde demais")

    assert error.value.code == "account_closed"
