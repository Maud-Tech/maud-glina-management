from datetime import timedelta
from decimal import Decimal

import pytest
from django.apps import apps

from maud.modules.positions.features.view_policy_statement.handler import (
    PolicyStatementQuery,
    execute,
)
from maud.modules.positions.tests.factories import create_closing
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def test_statement_uses_economic_effect_dates_without_changing_final_balance() -> None:
    setup = create_setup()
    operation = TODAY + timedelta(days=3)
    settlement = TODAY + timedelta(days=4)
    create_closing(setup, TODAY, nav="10000", shares="100", unit_price="100")
    create_closing(setup, operation, nav="10000", shares="100", unit_price="100")
    create_closing(setup, settlement, nav="10000", shares="100", unit_price="100")
    ticket = apps.get_model("transactions", "TransactionTicket").objects.create(
        policy=setup.policy,
        transaction_type="BUY",
        operation_date=operation,
        settlement_date=settlement,
        created_by=setup.actor,
        updated_by=setup.actor,
    )
    leg_model = apps.get_model("transactions", "TransactionLeg")
    leg_model.objects.create(
        ticket=ticket,
        account=setup.account,
        asset=setup.asset,
        quantity=Decimal("10"),
        unit_price=Decimal("10"),
    )
    leg_model.objects.create(
        ticket=ticket,
        account=setup.account,
        asset=setup.cash_asset,
        quantity=Decimal("-100"),
    )

    full = execute(PolicyStatementQuery(setup.policy.id, operation, settlement))
    settlement_only = execute(PolicyStatementQuery(setup.policy.id, settlement, settlement))

    assert [(row.effect_date, row.stage, row.asset_family) for row in full.rows] == [
        (operation, "OPERATION", "EQUITY"),
        (settlement, "SETTLEMENT", "CASH"),
    ]
    assert len(settlement_only.rows) == 1
    assert full.final_net_asset_value == settlement_only.final_net_asset_value == Decimal("10000")
