"""Roteiro de teste: abre o primeiro dia, espera o passivo, lança as boletas uma vez e processa."""

import json
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps
from django.conf import settings
from django.contrib.auth.models import User

from maud.modules.assets import api as assets_api
from maud.modules.onboarding.features.run_scenario_day.handler import (
    close_day,
    current_day,
    open_first_day,
)
from maud.modules.onboarding.features.run_scenario_day.schemas import ScenarioFile
from maud.modules.onboarding.features.seed_environment.handler import (
    SeedEnvironmentCommand,
)
from maud.modules.onboarding.features.seed_environment.handler import (
    execute as seed_environment,
)
from maud.modules.onboarding.features.seed_environment.schemas import SeedFile
from maud.modules.products import api as products_api
from maud.modules.transactions import api as transactions_api
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db

LOCAL_TEST = settings.BASE_DIR / "local-test"
FIRST, SECOND = date(2026, 11, 3), date(2026, 11, 4)


@pytest.fixture
def actor() -> int:
    user = User.objects.create_user("scenario-operator")
    seed = SeedFile.model_validate(json.loads((LOCAL_TEST / "seed.json").read_text()))
    seed_environment(SeedEnvironmentCommand(actor_id=user.pk, seed=seed, apply=True))
    return int(user.pk)


@pytest.fixture
def scenario() -> ScenarioFile:
    return ScenarioFile.model_validate(json.loads((LOCAL_TEST / "scenario.json").read_text()))


def contribution_from_shareholder(actor: int, on: date, amount: str) -> None:
    """O passivo entrega o aporte liquidado; aqui a boleta de caixa entra direto."""
    policy = products_api.policy_view_by_product_code("202611999901")
    assert policy is not None
    account_id = transactions_api.capital_movement_account_id(policy.id, "USD")
    cash = assets_api.cash_asset_id("USD")
    assert account_id is not None and cash is not None
    transactions_api.create_ticket(
        actor_id=actor,
        policy_id=policy.id,
        transaction_type="CONTRIBUTION",
        operation_date=on,
        settlement_date=on,
        legs=(
            transactions_api.LegData(
                account_id=account_id, asset_id=cash, quantity=Decimal(amount)
            ),
        ),
    )


def scenario_tickets() -> Any:
    return apps.get_model("transactions", "TransactionTicket").objects.filter(
        source_provider="scenario"
    )


def test_first_day_opens_at_scenario_start(actor: int, scenario: ScenarioFile) -> None:
    assert current_day(scenario).status == "NONE"

    day = open_first_day(actor, scenario)

    assert (day.processing_date, day.status) == (FIRST, "OPEN")


def test_close_without_shareholder_movements_is_refused(actor: int, scenario: ScenarioFile) -> None:
    open_first_day(actor, scenario)

    with pytest.raises(DomainError) as error:
        close_day(actor, scenario, FIRST)

    assert error.value.code == "scenario_capital_missing"


def test_wrong_day_is_refused(actor: int, scenario: ScenarioFile) -> None:
    open_first_day(actor, scenario)

    with pytest.raises(DomainError) as error:
        close_day(actor, scenario, SECOND)

    assert error.value.code == "scenario_day_mismatch"


def test_days_are_processed_and_trades_are_created_once(actor: int, scenario: ScenarioFile) -> None:
    open_first_day(actor, scenario)
    contribution_from_shareholder(actor, FIRST, "1000000.00")

    first = close_day(actor, scenario, FIRST)
    second = close_day(actor, scenario, SECOND)

    assert first.closing.net_asset_value == Decimal("1000000")
    assert first.closing.unit_price == Decimal("100")
    assert (first.created_trades, second.created_trades) == (0, 4)
    assert scenario_tickets().count() == 4
    # Caixa paga em centavos; a posição vale quantidade × preço com todas as casas:
    # Pimco 181.199,9992 pago 181.200,00 (-0,0008); General Atlantic 124.448,163 pago
    # 124.448,16 (+0,003). O PL de 04/11 fica 0,0022 acima do aporte.
    assert second.closing.net_asset_value == Decimal("1000000.0022")
    assert current_day(scenario).processing_date == date(2026, 11, 5)
