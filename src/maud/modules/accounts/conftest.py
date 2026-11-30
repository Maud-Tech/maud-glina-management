"""Fixtures dos testes do módulo accounts.

Apólice e prestadores pertencem a outros módulos: entram pelo `apps.get_model` (o import-linter
não deixa este módulo importar as partes internas deles).
"""

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from django.apps import apps

from maud.modules.accounts.features.create_fee_schedule.handler import (
    CreateFeeScheduleCommand,
)
from maud.modules.accounts.features.create_fee_schedule.handler import (
    execute as create_fee_schedule,
)
from maud.modules.accounts.features.open_account.handler import OpenAccountCommand
from maud.modules.accounts.features.open_account.handler import execute as open_account
from maud.modules.accounts.responses import AccountResponse, FeeScheduleResponse
from maud.modules.accounts.testing import ACCOUNT_TERMS, CUSTODY_FEE, NOW, TODAY
from maud.shared.clock import FixedClock, use_clock


@pytest.fixture(autouse=True)
def clock() -> Iterator[FixedClock]:
    with use_clock(FixedClock(NOW)) as fixed:
        assert isinstance(fixed, FixedClock)
        yield fixed


@pytest.fixture
def actor(db: None, django_user_model: Any) -> Any:
    return django_user_model.objects.create_user("operadora")


def company(name: str) -> Any:
    return apps.get_model("entities", "Entity").objects.create(
        entity_kind="COMPANY", display_name=name
    )


def provider(name: str, *roles: str) -> Any:
    return apps.get_model("providers", "ServiceProvider").objects.create(
        entity=company(name), roles=list(roles)
    )


@pytest.fixture
def usd(db: None) -> Any:
    return apps.get_model("entities", "Currency").objects.create(
        code="USD", name="US Dollar", symbol="US$"
    )


@pytest.fixture
def custodian(db: None) -> Any:
    return provider("Banco Custódia", "CUSTODIAN")


@pytest.fixture
def broker(db: None) -> Any:
    return provider("Corretora Exemplo", "BROKER")


@pytest.fixture
def policy(usd: Any) -> Any:
    product = apps.get_model("products", "Product").objects.create(
        code="GLINA-USD-01", name="Glina", base_currency=usd, status="ACTIVE"
    )
    return apps.get_model("products", "Policy").objects.create(
        product=product,
        policy_number="AP-0001",
        insurer_entity=company("Seguradora Exemplo"),
        currency=usd,
        effective_from=TODAY - timedelta(days=30),
        effective_until=TODAY + timedelta(days=365),
        status="ACTIVE",
    )


@pytest.fixture
def account(actor: Any, policy: Any, custodian: Any) -> AccountResponse:
    return open_account(
        OpenAccountCommand(
            actor_id=actor.id, policy_id=policy.id, custodian_id=custodian.id, terms=ACCOUNT_TERMS
        )
    )


@pytest.fixture
def custodian_fee(actor: Any, account: AccountResponse) -> FeeScheduleResponse:
    return create_fee_schedule(
        CreateFeeScheduleCommand(
            actor_id=actor.id, account_id=account.id, effective_from=TODAY, terms=CUSTODY_FEE
        )
    )
