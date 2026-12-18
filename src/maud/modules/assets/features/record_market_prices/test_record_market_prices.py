from datetime import date
from decimal import Decimal

import pytest
from django.apps import apps

from maud.modules.assets.api import MarketPrice, record_market_prices
from maud.modules.assets.models import Asset, AssetPrice, CashAsset

pytestmark = pytest.mark.django_db
DAY = date(2026, 12, 17)


def usd_cash() -> Asset:
    currency_model = apps.get_model("entities", "Currency")
    usd = currency_model.objects.create(code="USD", name="Dólar", symbol="US$")
    currency_model.objects.create(code="BRL", name="Real", symbol="R$")
    asset = Asset.objects.create(
        asset_family=Asset.Family.CASH,
        name="Dólar",
        short_name="USD",
        currency=usd,
        market_type=Asset.MarketType.NOT_APPLICABLE,
    )
    CashAsset.objects.create(asset=asset, currency=usd)
    return asset


def test_records_missing_prices_and_only_compares_existing_ones() -> None:
    asset = usd_cash()
    AssetPrice.objects.create(
        asset=asset,
        price_date=DAY,
        price=Decimal("5.5"),
        currency_id="BRL",
        price_type=AssetPrice.Type.MKT,
    )

    result = record_market_prices(
        (
            MarketPrice(asset.id, DAY, Decimal("5.6"), "BRL"),
            MarketPrice(asset.id, date(2026, 12, 18), Decimal("5.7"), "BRL"),
        )
    )

    assert (result.created, result.existing) == (1, 1)
    assert len(result.differences) == 1
    assert AssetPrice.objects.get(asset=asset, price_date=DAY).price == Decimal("5.5")
    assert AssetPrice.objects.filter(asset=asset).count() == 2


def test_running_twice_creates_nothing_the_second_time() -> None:
    asset = usd_cash()
    prices = (MarketPrice(asset.id, DAY, Decimal("5.6"), "BRL"),)

    record_market_prices(prices)
    result = record_market_prices(prices)

    assert (result.created, result.existing, result.differences) == (0, 1, ())


def test_unknown_currency_writes_nothing() -> None:
    asset = usd_cash()

    with pytest.raises(ValueError, match="JPY"):
        record_market_prices(
            (
                MarketPrice(asset.id, DAY, Decimal("5.6"), "BRL"),
                MarketPrice(asset.id, DAY, Decimal("150"), "JPY"),
            )
        )

    assert not AssetPrice.objects.exists()
