from decimal import Decimal

import pytest
from django.apps import apps

from maud.modules.positions.features.view_policy_holdings.handler import (
    PolicyHoldingsQuery,
    execute,
)
from maud.modules.positions.models import ClosedObligation, ClosedPosition
from maud.modules.positions.tests.factories import create_closing
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def test_holdings_separate_investments_cash_receivables_and_payables() -> None:
    setup = create_setup()
    closing = create_closing(setup, TODAY, nav="1180", shares="11.8", unit_price="100")
    ClosedPosition.objects.create(
        closing=closing,
        account=setup.account,
        asset=setup.cash_asset,
        position_date=TODAY,
        open_date=TODAY,
        quantity=Decimal("1000"),
        current_price=Decimal("1"),
    )
    ClosedPosition.objects.create(
        closing=closing,
        account=setup.account,
        asset=setup.asset,
        position_date=TODAY,
        open_date=TODAY,
        quantity=Decimal("10"),
        current_price=Decimal("20"),
    )
    ticket_model = apps.get_model("transactions", "TransactionTicket")
    for amount, ticket_type in ((Decimal("30"), "SELL"), (Decimal("-50"), "BUY")):
        ticket = ticket_model.objects.create(
            policy=setup.policy,
            transaction_type=ticket_type,
            operation_date=TODAY,
            settlement_date=TODAY,
            created_by=setup.actor,
            updated_by=setup.actor,
        )
        ClosedObligation.objects.create(
            closing=closing,
            ticket=ticket,
            account=setup.account,
            currency="USD",
            amount=amount,
        )

    result = execute(PolicyHoldingsQuery(setup.policy.id, TODAY))

    assert result.invested_value == Decimal("200")
    assert result.cash_value == Decimal("1000")
    assert result.receivable_value == Decimal("30")
    assert result.payable_value == Decimal("50")
    assert result.net_asset_value == Decimal("1180")


def test_holdings_convert_foreign_obligations_to_policy_currency() -> None:
    setup = create_setup()
    closing = create_closing(setup, TODAY, nav="108", shares="1.08", unit_price="100")
    currency_model = apps.get_model("entities", "Currency")
    asset_model = apps.get_model("assets", "Asset")
    eur = currency_model.objects.create(code="EUR", name="Euro", symbol="EUR")
    eur_cash = asset_model.objects.create(
        asset_family="CASH",
        name="Euro Cash",
        short_name="EUR",
        currency=eur,
        market_type="NOT_APPLICABLE",
    )
    apps.get_model("assets", "CashAsset").objects.create(asset=eur_cash, currency=eur)
    apps.get_model("assets", "AssetPrice").objects.create(
        asset=eur_cash,
        price_date=TODAY,
        price=Decimal("1.08"),
        currency_id="USD",
        price_type="MKT",
    )
    ticket = apps.get_model("transactions", "TransactionTicket").objects.create(
        policy=setup.policy,
        transaction_type="SELL",
        operation_date=TODAY,
        settlement_date=TODAY,
        created_by=setup.actor,
        updated_by=setup.actor,
    )
    ClosedObligation.objects.create(
        closing=closing,
        ticket=ticket,
        account=setup.account,
        currency="EUR",
        amount=Decimal("100"),
    )

    result = execute(PolicyHoldingsQuery(setup.policy.id, TODAY))

    assert result.receivable_value == Decimal("108.00")
    assert result.obligations[0].currency == "EUR"
    assert result.obligations[0].amount == Decimal("100")
