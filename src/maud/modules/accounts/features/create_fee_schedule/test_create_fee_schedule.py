from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps

from maud.modules.accounts.domain.fees import FeeTerms
from maud.modules.accounts.features.create_fee_schedule.handler import (
    CreateFeeScheduleCommand,
    execute,
)
from maud.modules.accounts.models import AccountChange
from maud.modules.accounts.responses import AccountResponse, FeeScheduleResponse
from maud.modules.accounts.testing import CUSTODY_FEE, TODAY
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db


def test_account_fee_is_charged_by_the_custodian_in_account_currency(
    custodian: Any, custodian_fee: FeeScheduleResponse
) -> None:
    assert (custodian_fee.version, custodian_fee.provider_id) == (1, custodian.id)
    assert (custodian_fee.currency, custodian_fee.day_count_basis) == ("USD", 252)
    change = AccountChange.objects.get(object_type="FEE_SCHEDULE")
    assert change.changes["variable_rate_pct"] == [None, "0.080000"]


def test_new_version_starts_later_and_needs_reason(
    actor: Any, account: AccountResponse, custodian_fee: FeeScheduleResponse
) -> None:
    def new_version(days: int, reason: str = "") -> FeeScheduleResponse:
        return execute(
            CreateFeeScheduleCommand(
                actor_id=actor.id,
                account_id=account.id,
                effective_from=TODAY + timedelta(days=days),
                terms=FeeTerms(fixed_amount=Decimal("1500.00")),
                reason=reason,
            )
        )

    with pytest.raises(DomainError) as error:
        new_version(0, "renegociado")
    assert error.value.code == "fee_effective_date_not_after_previous"
    with pytest.raises(DomainError) as error:
        new_version(31)
    assert error.value.code == "fee_reason_required"

    second = new_version(31, "renegociado")
    assert (second.version, second.reason) == (2, "renegociado")


def test_policy_fee_is_charged_by_the_insurer_who_becomes_provider(actor: Any, policy: Any) -> None:
    fee = execute(
        CreateFeeScheduleCommand(
            actor_id=actor.id,
            policy_id=policy.id,
            effective_from=TODAY,
            terms=FeeTerms(variable_rate_pct=Decimal("0.5")),
        )
    )

    insurer = apps.get_model("providers", "ServiceProvider").objects.get(pk=fee.provider_id)
    assert insurer.entity_id == policy.insurer_entity_id
    assert insurer.roles == ["INSURER"]
    assert (fee.policy_id, fee.account_id, fee.version) == (policy.id, None, 1)


def test_fee_needs_exactly_one_owner(actor: Any, policy: Any, account: AccountResponse) -> None:
    for owner in ({}, {"policy_id": policy.id, "account_id": account.id}):
        with pytest.raises(DomainError) as error:
            execute(
                CreateFeeScheduleCommand(
                    actor_id=actor.id, effective_from=TODAY, terms=CUSTODY_FEE, **owner
                )
            )
        assert error.value.code == "fee_owner_required"
