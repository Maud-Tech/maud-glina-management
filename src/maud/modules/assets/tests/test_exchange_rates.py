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
