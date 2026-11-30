from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest

from maud.modules.accounts.domain.fees import FeeTerms
from maud.modules.accounts.features.change_account_status.handler import (
    ChangeAccountStatusCommand,
)
from maud.modules.accounts.features.change_account_status.handler import (
    execute as change_status,
)
from maud.modules.accounts.features.create_fee_schedule.handler import (
    CreateFeeScheduleCommand,
)
from maud.modules.accounts.features.create_fee_schedule.handler import (
    execute as create_fee,
)
from maud.modules.accounts.features.get_account.handler import GetAccountQuery
from maud.modules.accounts.features.get_account.handler import execute as get_account
from maud.modules.accounts.features.list_account_history.handler import (
    ListAccountHistoryQuery,
)
from maud.modules.accounts.features.list_account_history.handler import (
    execute as list_history,
)
from maud.modules.accounts.features.list_fee_schedules.handler import ListFeeSchedulesQuery
from maud.modules.accounts.features.list_fee_schedules.handler import (
    execute as list_fees,
)
from maud.modules.accounts.features.list_policy_accounts.handler import (
    ListPolicyAccountsQuery,
    execute,
)
from maud.modules.accounts.features.open_account.handler import OpenAccountCommand
from maud.modules.accounts.features.open_account.handler import execute as open_account
from maud.modules.accounts.responses import AccountResponse, FeeScheduleResponse
from maud.modules.accounts.testing import ACCOUNT_TERMS, CUSTODY_FEE, TODAY
from maud.shared.clock import FixedClock

pytestmark = pytest.mark.django_db


def test_accounts_list_open_first_with_names_and_fee_in_force(
    actor: Any,
    policy: Any,
    custodian: Any,
    broker: Any,
    account: AccountResponse,
    custodian_fee: FeeScheduleResponse,
) -> None:
    change_status(
        ChangeAccountStatusCommand(actor_id=actor.id, account_id=account.id, status="ACTIVE")
    )
    open_account(
        OpenAccountCommand(
            actor_id=actor.id,
            policy_id=policy.id,
            custodian_id=custodian.id,
            broker_id=broker.id,
            terms=replace(ACCOUNT_TERMS, external_id="CASH-001", account_type="CASH"),
        )
    )

    rows = execute(ListPolicyAccountsQuery(policy_id=policy.id))

    assert [(r.external_id, r.status, r.fee_version) for r in rows] == [
        ("CUST-001", "ACTIVE", 1),
        ("CASH-001", "DRAFT", None),
    ]
    assert (rows[1].custodian, rows[1].broker) == ("Banco Custódia", "Corretora Exemplo")


def test_detail_and_versions_show_the_fee_that_applies_today(
    actor: Any, account: AccountResponse, custodian_fee: FeeScheduleResponse
) -> None:
    create_fee(
        CreateFeeScheduleCommand(
            actor_id=actor.id,
            account_id=account.id,
            effective_from=TODAY + timedelta(days=30),
            terms=FeeTerms(fixed_amount=Decimal("100.00")),
            reason="reajuste",
        )
    )

    detail = get_account(GetAccountQuery(account_id=account.id))
    versions = list_fees(ListFeeSchedulesQuery(account_id=account.id))

    assert detail.custodian == "Banco Custódia"
    assert detail.fee_in_force is not None and detail.fee_in_force.version == 1
    assert [(v.fee.version, v.in_force) for v in versions] == [(2, False), (1, True)]


def test_history_lists_newest_first_with_author(
    actor: Any,
    clock: FixedClock,
    policy: Any,
    account: AccountResponse,
) -> None:
    clock.advance(timedelta(minutes=5))
    create_fee(
        CreateFeeScheduleCommand(
            actor_id=actor.id, account_id=account.id, effective_from=TODAY, terms=CUSTODY_FEE
        )
    )

    entries = list_history(ListAccountHistoryQuery(policy_id=policy.id))

    assert [e.object_type for e in entries] == ["FEE_SCHEDULE", "ACCOUNT"]
    assert all(e.changed_by == "operadora" for e in entries)
