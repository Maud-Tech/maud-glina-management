from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps

from maud.modules.positions.features.preview_daily_processing.handler import (
    PreviewDailyProcessingQuery,
    execute,
)
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def setup_foreign_cost() -> tuple[Any, Any, Any]:
    setup = create_setup()
    currency_model = apps.get_model("entities", "Currency")
    asset_model = apps.get_model("assets", "Asset")
    cash_model = apps.get_model("assets", "CashAsset")
    eur = currency_model.objects.create(code="EUR", name="Euro", symbol="€")
    eur_cash = asset_model.objects.create(
        asset_family="CASH",
        name="Euro",
        short_name="EUR",
        currency=eur,
        market_type="NOT_APPLICABLE",
    )
    cash_model.objects.create(asset=eur_cash, currency=eur)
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
    apps.get_model("transactions", "PolicyProcessingState").objects.create(
        policy=setup.policy,
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,
    )
    return setup, eur, eur_cash


def test_preview_names_missing_exchange_rate_before_processing() -> None:
    setup, _, _ = setup_foreign_cost()

    result = execute(PreviewDailyProcessingQuery(setup.policy.id))

    assert "Falta taxa de câmbio de EUR para USD." in result.blockers
    assert "Falta taxa de câmbio de USD para EUR." in result.blockers


def test_preview_accepts_direct_rate_for_both_conversion_directions() -> None:
    setup, _, eur_cash = setup_foreign_cost()
    apps.get_model("assets", "AssetPrice").objects.create(
        asset=eur_cash,
        price_date=TODAY,
        price=Decimal("1.10"),
        currency=setup.policy.currency,
        price_type="MKT",
    )

    result = execute(PreviewDailyProcessingQuery(setup.policy.id))

    assert not [item for item in result.blockers if "taxa de câmbio" in item]
    assert {item.asset_name for item in result.prices if item.asset_name.startswith("Câmbio")} == {
        "Câmbio EUR/USD",
        "Câmbio USD/EUR",
    }


def test_preview_accepts_and_warns_about_exchange_rates_crossed_through_brl() -> None:
    setup, _, eur_cash = setup_foreign_cost()
    currency_model = apps.get_model("entities", "Currency")
    asset_model = apps.get_model("assets", "Asset")
    brl = currency_model.objects.create(code="BRL", name="Real", symbol="R$")
    brl_cash = asset_model.objects.create(
        asset_family="CASH",
        name="Real",
        short_name="BRL",
        currency=brl,
        market_type="NOT_APPLICABLE",
    )
    apps.get_model("assets", "CashAsset").objects.create(asset=brl_cash, currency=brl)
    apps.get_model("assets", "AssetPrice").objects.create(
        asset=eur_cash,
        price_date=TODAY - timedelta(days=2),
        price=Decimal("6"),
        currency=brl,
        price_type="MKT",
    )
    apps.get_model("assets", "AssetPrice").objects.create(
        asset=setup.cash_asset,
        price_date=TODAY,
        price=Decimal("5"),
        currency=brl,
        price_type="MKT",
    )

    result = execute(PreviewDailyProcessingQuery(setup.policy.id))

    assert not [item for item in result.blockers if "taxa de câmbio" in item]
    assert {item.asset_name for item in result.prices if item.asset_name.startswith("Câmbio")} == {
        "Câmbio EUR/USD",
        "Câmbio USD/EUR",
    }
    assert "Câmbio EUR/USD: usando taxa de 09/12/2026." in result.warnings
    assert "Câmbio USD/EUR: usando taxa de 09/12/2026." in result.warnings
