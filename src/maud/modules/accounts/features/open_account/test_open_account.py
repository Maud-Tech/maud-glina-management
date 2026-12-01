from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest
from django.apps import apps

from maud.modules.accounts.features.open_account.handler import OpenAccountCommand, execute
from maud.modules.accounts.models import AccountChange, PolicyAccount
from maud.modules.accounts.responses import AccountResponse
from maud.modules.accounts.testing import ACCOUNT_TERMS, TODAY
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db


def open_with(actor: Any, policy: Any, custodian: Any, **changes: Any) -> AccountResponse:
    broker_id = changes.pop("broker_id", None)
    return execute(
        OpenAccountCommand(
            actor_id=actor.id,
            policy_id=policy.id,
            custodian_id=custodian.id,
            broker_id=broker_id,
            terms=replace(ACCOUNT_TERMS, **changes),
        )
    )


def code_of(call: Any) -> str:
    with pytest.raises(DomainError) as error:
        call()
    return error.value.code


def test_account_opens_as_draft_in_policy_currency_with_history(
    actor: Any, policy: Any, custodian: Any, broker: Any
) -> None:
    account = open_with(actor, policy, custodian, broker_id=broker.id, executed_by="BROKER")

    assert (account.status, account.currency, account.external_id) == ("DRAFT", "USD", "CUST-001")
    change = AccountChange.objects.get()
    assert (change.action, change.policy_id, change.account_id) == (
        "CREATED",
        policy.id,
        account.id,
    )
    assert change.changes["external_id"] == [None, "CUST-001"]


def test_account_only_opens_in_active_policy(actor: Any, policy: Any, custodian: Any) -> None:
    policy.status = "EXPIRED"
    policy.save()

    assert code_of(lambda: open_with(actor, policy, custodian)) == "account_policy_not_active"


def test_account_must_fit_inside_policy(actor: Any, policy: Any, custodian: Any) -> None:
    assert (
        code_of(
            lambda: open_with(actor, policy, custodian, effective_from=TODAY - timedelta(days=60))
        )
        == "account_outside_policy_validity"
    )


def test_custodian_needs_the_custodian_role(actor: Any, policy: Any, broker: Any) -> None:
    assert code_of(lambda: open_with(actor, policy, broker)) == "provider_role_missing"


def test_broker_is_required_when_broker_executes(actor: Any, policy: Any, custodian: Any) -> None:
    assert (
        code_of(lambda: open_with(actor, policy, custodian, executed_by="BROKER"))
        == "account_broker_required"
    )


def test_account_number_is_unique_per_custodian(actor: Any, policy: Any, custodian: Any) -> None:
    open_with(actor, policy, custodian)

    assert code_of(lambda: open_with(actor, policy, custodian)) == "account_external_id_taken"
    assert PolicyAccount.objects.count() == 1


def test_unknown_policy_is_not_found(actor: Any, custodian: Any, usd: Any) -> None:
    class Missing:
        id = "00000000-0000-0000-0000-000000000000"

    assert code_of(lambda: open_with(actor, Missing, custodian)) == "policy_not_found"


def test_account_may_use_another_currency_while_draft(
    actor: Any, policy: Any, custodian: Any
) -> None:
    apps.get_model("entities", "Currency").objects.create(code="EUR", name="Euro", symbol="€")
    opened = execute(
        OpenAccountCommand(
            actor_id=actor.id,
            policy_id=policy.id,
            custodian_id=custodian.id,
            terms=ACCOUNT_TERMS,
            currency="eur",
        )
    )
    assert opened.currency == "EUR"

    with pytest.raises(DomainError) as error:
        execute(
            OpenAccountCommand(
                actor_id=actor.id,
                policy_id=policy.id,
                custodian_id=custodian.id,
                terms=replace(ACCOUNT_TERMS, external_id="CUST-002"),
                currency="XXX",
            )
        )
    assert error.value.code == "account_currency_invalid"
