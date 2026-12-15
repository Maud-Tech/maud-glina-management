from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps

from maud.modules.positions.features.process_daily_range.handler import (
    ProcessDailyRangeCommand,
    execute,
)
from maud.modules.positions.features.schedule_cost_payment.handler import (
    ScheduleCostPaymentCommand,
)
from maud.modules.positions.features.schedule_cost_payment.handler import (
    execute as schedule_payment,
)
from maud.modules.positions.models import (
    ClosedObligation,
    ClosedPosition,
    CostPayable,
    DailyCostAccrual,
)
from maud.modules.positions.tests.factories import create_closing
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db
PROCESSING_DAY = TODAY + timedelta(days=3)


def foreign_cash(code: str = "EUR") -> tuple[Any, Any]:
    currency_model = apps.get_model("entities", "Currency")
    asset_model = apps.get_model("assets", "Asset")
    cash_model = apps.get_model("assets", "CashAsset")
    currency = currency_model.objects.create(code=code, name=code, symbol=code)
    asset = asset_model.objects.create(
        asset_family="CASH",
        name=code,
        short_name=code,
        currency=currency,
        market_type="NOT_APPLICABLE",
    )
    cash_model.objects.create(asset=asset, currency=currency)
    return currency, asset


def exchange_price(cash_asset: Any, target_currency: Any, rate: str, *, days_old: int = 0) -> None:
    apps.get_model("assets", "AssetPrice").objects.create(
        asset=cash_asset,
        price_date=PROCESSING_DAY - timedelta(days=days_old),
        price=Decimal(rate),
        currency=target_currency,
        price_type="MKT",
    )


def open_processing(setup: Any) -> None:
    apps.get_model("transactions", "PolicyProcessingState").objects.create(
        policy=setup.policy,
        processing_date=PROCESSING_DAY,
        status="OPEN",
        updated_by=setup.actor,
    )


def previous_cash(setup: Any, amount: str = "1000") -> Any:
    closing = create_closing(setup, TODAY, nav=amount, shares="10", unit_price="100")
    ClosedPosition.objects.create(
        closing=closing,
        account=setup.account,
        asset=setup.cash_asset,
        position_date=TODAY,
        open_date=TODAY,
        quantity=Decimal(amount),
        current_price=Decimal("1"),
    )
    return closing


def process(setup: Any) -> Any:
    return execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=PROCESSING_DAY,
        )
    )


def test_foreign_cash_is_converted_to_policy_currency() -> None:
    setup = create_setup()
    usd = setup.policy.currency
    _, eur_cash = foreign_cash()
    closing = create_closing(setup, TODAY, nav="100", shares="1", unit_price="100")
    ClosedPosition.objects.create(
        closing=closing,
        account=setup.account,
        asset=eur_cash,
        position_date=TODAY,
        open_date=TODAY,
        quantity=Decimal("100"),
        current_price=Decimal("1"),
    )
    exchange_price(eur_cash, usd, "1.10")
    open_processing(setup)

    run = process(setup)

    result = run.closings.get()
    assert run.status == "COMPLETED"
    assert result.net_asset_value == Decimal("110")
    assert result.positions.get(asset=eur_cash).current_price == Decimal("1.10")


def test_foreign_cash_is_converted_through_brl() -> None:
    setup = create_setup()
    _, eur_cash = foreign_cash()
    brl, _ = foreign_cash("BRL")
    closing = create_closing(setup, TODAY, nav="100", shares="1", unit_price="100")
    ClosedPosition.objects.create(
        closing=closing,
        account=setup.account,
        asset=eur_cash,
        position_date=TODAY,
        open_date=TODAY,
        quantity=Decimal("100"),
        current_price=Decimal("1"),
    )
    exchange_price(eur_cash, brl, "6")
    exchange_price(setup.cash_asset, brl, "5")
    open_processing(setup)

    run = process(setup)

    result = run.closings.get()
    assert run.status == "COMPLETED"
    assert result.net_asset_value == Decimal("120")
    assert result.positions.get(asset=eur_cash).current_price == Decimal("1.2")


def test_foreign_asset_price_is_converted_to_policy_currency() -> None:
    setup = create_setup()
    usd = setup.policy.currency
    eur, eur_cash = foreign_cash()
    asset_model = apps.get_model("assets", "Asset")
    asset = asset_model.objects.create(
        asset_family="EQUITY",
        name="European Equity",
        short_name="EU EQ",
        currency=eur,
        market_type="LISTED",
    )
    closing = create_closing(setup, TODAY, nav="200", shares="2", unit_price="100")
    ClosedPosition.objects.create(
        closing=closing,
        account=setup.account,
        asset=asset,
        position_date=TODAY,
        open_date=TODAY,
        quantity=Decimal("10"),
        current_price=Decimal("20"),
    )
    apps.get_model("assets", "AssetPrice").objects.create(
        asset=asset,
        price_date=PROCESSING_DAY,
        price=Decimal("20"),
        currency=eur,
        price_type="MKT",
    )
    exchange_price(eur_cash, usd, "1.10")
    open_processing(setup)

    run = process(setup)

    result = run.closings.get()
    assert run.status == "COMPLETED"
    assert result.net_asset_value == Decimal("220")
    assert result.positions.get(asset=asset).current_price == Decimal("22")


def test_foreign_obligation_is_converted_to_policy_currency() -> None:
    setup = create_setup()
    usd = setup.policy.currency
    _, eur_cash = foreign_cash()
    closing = previous_cash(setup)
    ticket = apps.get_model("transactions", "TransactionTicket").objects.create(
        policy=setup.policy,
        transaction_type="BUY",
        operation_date=TODAY,
        settlement_date=PROCESSING_DAY + timedelta(days=1),
        created_by=setup.actor,
        updated_by=setup.actor,
    )
    ClosedObligation.objects.create(
        closing=closing,
        ticket=ticket,
        account=setup.account,
        currency="EUR",
        amount=Decimal("-100"),
    )
    exchange_price(eur_cash, usd, "1.10")
    open_processing(setup)

    run = process(setup)

    assert run.status == "COMPLETED"
    assert run.closings.get().net_asset_value == Decimal("890")


def test_foreign_cost_is_calculated_in_contract_currency_and_reduces_policy_nav() -> None:
    setup = create_setup()
    usd = setup.policy.currency
    eur, eur_cash = foreign_cash()
    previous_cash(setup, "10000")
    apps.get_model("accounts", "FeeSchedule").objects.create(
        account=setup.account,
        provider_id=setup.account.custodian_id,
        version=1,
        effective_from=TODAY,
        currency=eur,
        variable_rate_pct=Decimal("1"),
        fixed_period="MONTHLY",
        rate_convention="LINEAR",
        day_count_basis=252,
        calculation_base="MARKET_VALUE",
        accrual_frequency="DAILY",
        billing_frequency="MONTHLY",
        prorate_partial_periods=True,
        created_by=setup.actor,
        created_at=datetime(2026, 12, 11, tzinfo=UTC),
    )
    exchange_price(eur_cash, usd, "2")
    open_processing(setup)

    run = process(setup)

    accrual = DailyCostAccrual.objects.get()
    expected_eur = (Decimal("5000") * Decimal("0.01") / Decimal("252")).quantize(
        Decimal("0.000000000001")
    )
    assert run.status == "COMPLETED"
    assert accrual.currency == "EUR"
    assert accrual.calculation_base == Decimal("5000")
    assert accrual.accrued_amount == expected_eur
    assert run.closings.get().net_asset_value == Decimal("10000") - expected_eur * Decimal("2")


def test_missing_direct_and_inverse_rate_blocks_processing() -> None:
    setup = create_setup()
    _, eur_cash = foreign_cash()
    closing = create_closing(setup, TODAY, nav="100", shares="1", unit_price="100")
    ClosedPosition.objects.create(
        closing=closing,
        account=setup.account,
        asset=eur_cash,
        position_date=TODAY,
        open_date=TODAY,
        quantity=Decimal("100"),
        current_price=Decimal("1"),
    )
    open_processing(setup)

    run = process(setup)

    assert run.status == "FAILED"
    assert run.error_code == "exchange_rate_missing"


def test_foreign_cost_payment_removes_cash_and_payable_at_the_same_rate() -> None:
    setup = create_setup()
    usd = setup.policy.currency
    eur, eur_cash = foreign_cash()
    account_model = apps.get_model("accounts", "PolicyAccount")
    eur_account = account_model.objects.create(
        policy=setup.policy,
        account_type="CUSTODY",
        external_id="ACC-EUR",
        custodian=setup.account.custodian,
        currency=eur,
        executed_by="CUSTODIAN",
        order_channel="API",
        status="ACTIVE",
        statement_source="API",
        statement_frequency="DAILY",
        asset_identifier="ISIN",
    )
    closing = create_closing(setup, TODAY, nav="10200", shares="102", unit_price="100")
    ClosedPosition.objects.create(
        closing=closing,
        account=setup.account,
        asset=setup.cash_asset,
        position_date=TODAY,
        open_date=TODAY,
        quantity=Decimal("10000"),
        current_price=Decimal("1"),
    )
    ClosedPosition.objects.create(
        closing=closing,
        account=eur_account,
        asset=eur_cash,
        position_date=TODAY,
        open_date=TODAY,
        quantity=Decimal("100"),
        current_price=Decimal("2"),
    )
    apps.get_model("accounts", "FeeSchedule").objects.create(
        account=eur_account,
        provider_id=eur_account.custodian_id,
        version=1,
        effective_from=TODAY,
        currency=eur,
        variable_rate_pct=Decimal("1"),
        fixed_period="MONTHLY",
        rate_convention="LINEAR",
        day_count_basis=252,
        calculation_base="MARKET_VALUE",
        accrual_frequency="DAILY",
        billing_frequency="MONTHLY",
        prorate_partial_periods=True,
        created_by=setup.actor,
        created_at=datetime(2026, 12, 11, tzinfo=UTC),
    )
    apps.get_model("accounts", "CostPaymentAccount").objects.create(
        policy=setup.policy,
        currency=eur,
        account=eur_account,
    )
    exchange_price(eur_cash, usd, "2")
    open_processing(setup)
    execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=TODAY.replace(day=31),
        )
    )
    payable = CostPayable.objects.get()
    before = payable.policy.daily_closings.latest("closing_date")
    payment_date = PROCESSING_DAY.replace(year=2027, month=1, day=4)
    schedule_payment(ScheduleCostPaymentCommand(setup.actor.id, payable.id, payment_date))

    run = execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=payment_date,
        )
    )

    payable.refresh_from_db()
    result = run.closings.get(closing_date=payment_date)
    january_cost = DailyCostAccrual.objects.get(reference_date=payment_date).accrued_amount
    assert run.status == "COMPLETED"
    assert payable.currency == "EUR"
    assert payable.paid_amount == payable.amount
    assert result.positions.get(account=eur_account, asset=eur_cash).quantity == (
        Decimal("100") - payable.amount
    )
    assert result.net_asset_value == before.net_asset_value - january_cost * Decimal("2")
