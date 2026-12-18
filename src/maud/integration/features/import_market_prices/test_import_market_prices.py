from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps

from maud.integration.adapters.bcb.fake import FakePtaxClient
from maud.integration.adapters.fred.fake import FakeFredClient
from maud.integration.adapters.quotes import DailyQuote
from maud.integration.features.import_market_prices.handler import execute
from maud.modules.assets.api import latest_exchange_rates

pytestmark = pytest.mark.django_db
START, END = date(2026, 12, 14), date(2026, 12, 18)
DAY = date(2026, 12, 17)
Asset = apps.get_model("assets", "Asset")
AssetIdentifier = apps.get_model("assets", "AssetIdentifier")
AssetPrice = apps.get_model("assets", "AssetPrice")
CashAsset = apps.get_model("assets", "CashAsset")
PTAX = {
    "USD": (DailyQuote(DAY, Decimal("5.40")),),
    "EUR": (DailyQuote(DAY, Decimal("6.21")),),
}
FRED = {"SP500": (DailyQuote(DAY, Decimal("6974.08")),)}


def currency(code: str) -> Any:
    item = apps.get_model("entities", "Currency").objects.create(code=code, name=code, symbol=code)
    asset = Asset.objects.create(
        asset_family="CASH",
        name=code,
        short_name=code,
        currency=item,
        market_type="NOT_APPLICABLE",
    )
    CashAsset.objects.create(asset=asset, currency=item)
    return asset


def index(identifier: str, currency_code: str = "USD") -> Any:
    asset = Asset.objects.create(
        asset_family="GENERIC",
        name=identifier,
        short_name=identifier,
        currency_id=currency_code,
        market_type="NOT_APPLICABLE",
    )
    AssetIdentifier.objects.create(
        asset=asset, identifier_type="INTERNAL", value=identifier, is_primary=True
    )
    return asset


@pytest.fixture
def cash() -> dict[str, Any]:
    return {code: currency(code) for code in ("BRL", "USD", "EUR")}


def test_fills_fx_in_brl_and_registered_indices(cash: dict[str, Any]) -> None:
    spx = index("SPX")
    fred = FakeFredClient(FRED)

    report = execute(FakePtaxClient(PTAX), fred, START, END)

    assert report.created == 3 and report.failures == []
    usd = AssetPrice.objects.get(asset=cash["USD"], price_date=DAY)
    assert (usd.price, usd.currency_id, usd.price_type) == (Decimal("5.40"), "BRL", "MKT")
    assert AssetPrice.objects.get(asset=spx, price_date=DAY).currency_id == "USD"
    assert fred.calls == [(("SP500",), START, END)]
    assert "índice CCMP" in report.not_registered


def test_eur_usd_comes_from_the_brl_bridge(cash: dict[str, Any]) -> None:
    execute(FakePtaxClient(PTAX), FakeFredClient({}), START, END)

    rate = latest_exchange_rates({("EUR", "USD")}, END)[("EUR", "USD")]

    assert rate.rate == Decimal("6.21") / Decimal("5.40")
    assert rate.via_currency == "BRL"


def test_running_again_creates_nothing(cash: dict[str, Any]) -> None:
    index("SPX")
    execute(FakePtaxClient(PTAX), FakeFredClient(FRED), START, END)

    report = execute(FakePtaxClient(PTAX), FakeFredClient(FRED), START, END)

    assert (report.created, report.existing) == (0, 3)


def test_one_source_down_does_not_stop_the_other(cash: dict[str, Any]) -> None:
    index("SPX")

    report = execute(
        FakePtaxClient(PTAX, failing=frozenset({"EUR"})),
        FakeFredClient(FRED, failing=True),
        START,
        END,
    )

    assert report.created == 1
    assert AssetPrice.objects.filter(asset=cash["USD"]).exists()
    assert len(report.failures) == 2


def test_without_index_assets_fred_is_not_called(cash: dict[str, Any]) -> None:
    fred = FakeFredClient(FRED)

    execute(FakePtaxClient(PTAX), fred, START, END)

    assert fred.calls == []
