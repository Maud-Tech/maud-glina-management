"""Configuração da conta pagadora de custos."""

from typing import Any

import pytest
from django.apps import apps

from maud.modules.accounts.features.set_cost_payment_account.handler import (
    SetCostPaymentAccountCommand,
    execute,
)
from maud.modules.accounts.models import CostPaymentAccount, PolicyAccount
from maud.modules.accounts.responses import AccountResponse
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db


def activate(account: AccountResponse) -> None:
    PolicyAccount.objects.filter(id=account.id).update(status="ACTIVE")


def test_cost_payment_account_is_configured_by_policy_and_currency(
    actor: Any, policy: Any, account: AccountResponse
) -> None:
    activate(account)
    result = execute(
        SetCostPaymentAccountCommand(
            actor_id=actor.id,
            policy_id=policy.id,
            currency="USD",
            account_id=account.id,
        )
    )
    assert result.account_id == account.id
    assert CostPaymentAccount.objects.get().account_id == account.id


def test_cost_payment_account_rejects_inactive_or_foreign_policy_account(
    actor: Any, policy: Any, account: AccountResponse
) -> None:
    with pytest.raises(DomainError) as inactive:
        execute(
            SetCostPaymentAccountCommand(
                actor_id=actor.id,
                policy_id=policy.id,
                currency="USD",
                account_id=account.id,
            )
        )
    assert inactive.value.code == "cost_payment_account_not_active"

    activate(account)
    product = apps.get_model("products", "Product").objects.create(
        code="GLINA-USD-02",
        name="Outra apólice",
        base_currency=policy.currency,
        status="ACTIVE",
    )
    other_policy = apps.get_model("products", "Policy").objects.create(
        product=product,
        policy_number="AP-0002",
        insurer_entity=policy.insurer_entity,
        currency=policy.currency,
        effective_from=policy.effective_from,
        effective_until=policy.effective_until,
        status="ACTIVE",
    )
    with pytest.raises(DomainError) as foreign:
        execute(
            SetCostPaymentAccountCommand(
                actor_id=actor.id,
                policy_id=other_policy.id,
                currency="USD",
                account_id=account.id,
            )
        )
    assert foreign.value.code == "cost_payment_account_wrong_policy"
