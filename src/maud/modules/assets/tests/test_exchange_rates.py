from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps

from maud.modules.assets.api import latest_exchange_rates
from maud.modules.assets.models import Asset, AssetPrice, CashAsset

pytestmark = pytest.mark.django_db
TODAY = date(2026, 12, 15)


def currency(code: str) -> tuple[Any, Asset]:
    currency_model = apps.get_model("entities", "Currency")
    item = currency_model.objects.create(code=code, name=code, symbol=code)
    asset = Asset.objects.create(
        asset_family=Asset.Family.CASH,
        name=code,
        short_name=code,
        currency=item,
        market_type=Asset.MarketType.NOT_APPLICABLE,
    )
    CashAsset.objects.create(asset=asset, currency=item)
    return item, asset


def test_direct_exchange_rate_converts_foreign_currency() -> None:
    usd, _ = currency("USD")
    _, eur_cash = currency("EUR")
    AssetPrice.objects.create(
        asset=eur_cash,
        price_date=TODAY,
        price=Decimal("1.08"),
        currency=usd,
        price_type=AssetPrice.Type.MKT,
    )

    result = latest_exchange_rates({("EUR", "USD")}, TODAY)[("EUR", "USD")]

    assert result.rate == Decimal("1.08")
    assert result.inverted is False
    assert result.price_date == TODAY


def test_inverse_exchange_rate_is_used_when_direct_rate_is_missing() -> None:
    eur, _ = currency("EUR")
    _, usd_cash = currency("USD")
    AssetPrice.objects.create(
        asset=usd_cash,
        price_date=TODAY,
        price=Decimal("0.8"),
        currency=eur,
        price_type=AssetPrice.Type.MKT,
    )

    result = latest_exchange_rates({("EUR", "USD")}, TODAY)[("EUR", "USD")]

    assert result.rate == Decimal("1.25")
    assert result.inverted is True


def test_same_currency_uses_rate_one() -> None:
    result = latest_exchange_rates({("USD", "USD")}, TODAY)[("USD", "USD")]

    assert result.rate == Decimal("1")
    assert result.price_date == TODAY


def test_latest_exchange_rate_is_carried_from_previous_date() -> None:
    usd, _ = currency("USD")
    _, eur_cash = currency("EUR")
    AssetPrice.objects.create(
        asset=eur_cash,
        price_date=TODAY - timedelta(days=3),
        price=Decimal("1.07"),
        currency=usd,
        price_type=AssetPrice.Type.MD,
    )

    result = latest_exchange_rates({("EUR", "USD")}, TODAY)[("EUR", "USD")]

    assert result.rate == Decimal("1.07")
    assert result.price_date == TODAY - timedelta(days=3)


def test_direct_exchange_rate_has_priority_over_brl_bridge() -> None:
    brl, _ = currency("BRL")
    usd, usd_cash = currency("USD")
    _, eur_cash = currency("EUR")
    AssetPrice.objects.create(
        asset=eur_cash,
        price_date=TODAY,
        price=Decimal("1.10"),
        currency=usd,
        price_type=AssetPrice.Type.MKT,
    )
    AssetPrice.objects.create(
        asset=eur_cash,
        price_date=TODAY,
        price=Decimal("6"),
        currency=brl,
        price_type=AssetPrice.Type.MD,
    )
    AssetPrice.objects.create(
        asset=usd_cash,
        price_date=TODAY,
        price=Decimal("5"),
        currency=brl,
        price_type=AssetPrice.Type.MKT,
    )

    result = latest_exchange_rates({("EUR", "USD")}, TODAY)[("EUR", "USD")]

    assert result.rate == Decimal("1.10")
    assert result.via_currency is None


def test_inverse_exchange_rate_has_priority_over_brl_bridge() -> None:
    brl, _ = currency("BRL")
    eur, eur_cash = currency("EUR")
    _, usd_cash = currency("USD")
    AssetPrice.objects.create(
        asset=usd_cash,
        price_date=TODAY,
        price=Decimal("0.8"),
        currency=eur,
        price_type=AssetPrice.Type.MKT,
    )
    AssetPrice.objects.create(
        asset=eur_cash,
        price_date=TODAY,
        price=Decimal("6"),
        currency=brl,
        price_type=AssetPrice.Type.MD,
    )
    AssetPrice.objects.create(
        asset=usd_cash,
        price_date=TODAY,
        price=Decimal("5"),
        currency=brl,
        price_type=AssetPrice.Type.MD,
    )

    result = latest_exchange_rates({("EUR", "USD")}, TODAY)[("EUR", "USD")]

    assert result.rate == Decimal("1.25")
    assert result.inverted is True
    assert result.via_currency is None


def test_exchange_rate_is_calculated_through_brl() -> None:
    brl, _ = currency("BRL")
    _, usd_cash = currency("USD")
    _, eur_cash = currency("EUR")
    AssetPrice.objects.create(
        asset=eur_cash,
        price_date=TODAY,
        price=Decimal("6"),
        currency=brl,
        price_type=AssetPrice.Type.MKT,
    )
    AssetPrice.objects.create(
        asset=usd_cash,
        price_date=TODAY,
        price=Decimal("5"),
        currency=brl,
        price_type=AssetPrice.Type.MKT,
    )

    result = latest_exchange_rates({("EUR", "USD")}, TODAY)[("EUR", "USD")]

    assert result.rate == Decimal("1.2")
    assert result.via_currency == "BRL"
    assert result.price_date == TODAY


def test_brl_bridge_accepts_inverted_legs() -> None:
    brl, brl_cash = currency("BRL")
    eur, _ = currency("EUR")
    _, usd_cash = currency("USD")
    AssetPrice.objects.create(
        asset=brl_cash,
        price_date=TODAY,
        price=Decimal("0.2"),
        currency=eur,
        price_type=AssetPrice.Type.MKT,
    )
    AssetPrice.objects.create(
        asset=usd_cash,
        price_date=TODAY,
        price=Decimal("4"),
        currency=brl,
        price_type=AssetPrice.Type.MKT,
    )

    result = latest_exchange_rates({("EUR", "USD")}, TODAY)[("EUR", "USD")]

    assert result.rate == Decimal("1.25")
    assert result.via_currency == "BRL"


def test_brl_bridge_with_missing_leg_is_unavailable() -> None:
    brl, _ = currency("BRL")
    currency("USD")
    _, eur_cash = currency("EUR")
    AssetPrice.objects.create(
        asset=eur_cash,
        price_date=TODAY,
        price=Decimal("6"),
        currency=brl,
        price_type=AssetPrice.Type.MKT,
    )

    result = latest_exchange_rates({("EUR", "USD")}, TODAY)

    assert ("EUR", "USD") not in result


def test_brl_bridge_uses_oldest_reference_date() -> None:
    brl, _ = currency("BRL")
    _, usd_cash = currency("USD")
    _, eur_cash = currency("EUR")
    AssetPrice.objects.create(
        asset=eur_cash,
        price_date=TODAY - timedelta(days=2),
        price=Decimal("6"),
        currency=brl,
        price_type=AssetPrice.Type.MD,
    )
    AssetPrice.objects.create(
        asset=usd_cash,
        price_date=TODAY,
        price=Decimal("5"),
        currency=brl,
        price_type=AssetPrice.Type.MKT,
    )

    result = latest_exchange_rates({("EUR", "USD")}, TODAY)[("EUR", "USD")]

    assert result.rate == Decimal("1.2")
    assert result.price_date == TODAY - timedelta(days=2)
    assert result.price_type == AssetPrice.Type.MD
