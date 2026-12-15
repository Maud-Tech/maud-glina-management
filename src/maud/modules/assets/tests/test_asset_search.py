from datetime import date

import pytest
from django.apps import apps

from maud.modules.assets.api import search_asset_options
from maud.modules.assets.models import (
    Asset,
    AssetIdentifier,
    AssetListing,
    DebtInstrument,
    TradingVenue,
)

pytestmark = pytest.mark.django_db


def create_searchable_asset() -> Asset:
    currency_model = apps.get_model("entities", "Currency")
    country_model = apps.get_model("entities", "Country")
    usd = currency_model.objects.create(code="USD", name="US Dollar", symbol="US$")
    country = country_model.objects.create(code="US", name="United States", currency=usd)
    asset = Asset.objects.create(
        asset_family=Asset.Family.DEBT,
        name="US Treasury Note 10Y",
        short_name="UST10Y",
        currency=usd,
        market_type=Asset.MarketType.LISTED,
    )
    AssetIdentifier.objects.create(
        asset=asset,
        identifier_type=AssetIdentifier.Type.ISIN,
        value="US91282CJZ59",
        is_primary=True,
    )
    venue = TradingVenue.objects.create(code="NASDAQ", name="Nasdaq", country=country)
    AssetListing.objects.create(asset=asset, trading_venue=venue, ticker="T10Y", is_primary=True)
    DebtInstrument.objects.create(
        asset=asset,
        instrument_type=DebtInstrument.InstrumentType.NOTE,
        debt_type=DebtInstrument.DebtType.SOVEREIGN,
        maturity_date=date(2036, 11, 15),
        coupon_type=DebtInstrument.CouponType.FIXED,
        coupon_rate="4.25",
        perpetual=False,
    )
    return asset


@pytest.mark.parametrize("query", ["treasury", "UST10Y", "T10Y", "US91282CJZ59"])
def test_asset_search_matches_name_code_ticker_and_identifier(query: str) -> None:
    asset = create_searchable_asset()

    result = search_asset_options(query)

    assert [item.id for item in result] == [asset.id]


def test_asset_search_returns_family_currency_and_maturity() -> None:
    asset = create_searchable_asset()

    result = search_asset_options("T10Y")[0]

    assert result.id == asset.id
    assert result.family == "DEBT"
    assert result.currency == "USD"
    assert result.primary_ticker == "T10Y"
    assert result.maturity_date == date(2036, 11, 15)
