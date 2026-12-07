"""Contrato HTTP da consulta de preços de ativos."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps

from maud.modules.assets.models import Asset, AssetIdentifier, AssetPrice

pytestmark = pytest.mark.django_db
AT_DATE = date(2026, 12, 6)


@pytest.fixture
def usd() -> Any:
    currency_model = apps.get_model("entities", "Currency")
    return currency_model.objects.create(code="USD", name="US Dollar", symbol="US$")


def create_asset(usd: Any, name: str, isin: str | None = None) -> Asset:
    asset = Asset.objects.create(
        asset_family=Asset.Family.DEBT,
        name=name,
        short_name=name[:20],
        currency=usd,
        market_type=Asset.MarketType.OTC,
    )
    if isin:
        AssetIdentifier.objects.create(
            asset=asset,
            identifier_type=AssetIdentifier.Type.ISIN,
            value=isin,
            is_primary=True,
        )
    return asset


def create_price(
    asset: Asset,
    usd: Any,
    *,
    on: date = AT_DATE,
    price_type: str = AssetPrice.Type.MKT,
    price: str = "100.520000000000",
) -> AssetPrice:
    return AssetPrice.objects.create(
        asset=asset,
        price_date=on,
        price=Decimal(price),
        currency=usd,
        price_type=price_type,
    )


def test_asset_prices_for_date_return_contract(api: Any, usd: Any) -> None:
    asset = create_asset(usd, "US Treasury 10Y", "US91282CGM32")
    create_price(asset, usd)
    create_price(asset, usd, on=date(2026, 12, 5))

    response = api.get("/assets/prices", {"at_date": AT_DATE.isoformat()})

    assert response.status_code == 200
    assert response.json() == {
        "at_date": "2026-12-06",
        "prices": [
            {
                "asset_id": str(asset.id),
                "isin": "US91282CGM32",
                "asset_name": "US Treasury 10Y",
                "unit_price": "100.520000000000",
                "currency": "USD",
                "price_date": "2026-12-06",
                "price_type": "MKT",
            }
        ],
    }


def test_asset_prices_can_be_filtered_by_asset_ids(api: Any, usd: Any) -> None:
    wanted = create_asset(usd, "Wanted")
    other = create_asset(usd, "Other")
    create_price(wanted, usd)
    create_price(other, usd)

    response = api.get(
        "/assets/prices",
        {"at_date": AT_DATE.isoformat(), "asset_ids[]": str(wanted.id)},
    )

    assert [item["asset_id"] for item in response.json()["prices"]] == [str(wanted.id)]


def test_asset_prices_can_be_filtered_by_isins(api: Any, usd: Any) -> None:
    wanted = create_asset(usd, "Wanted", "WANTED000001")
    other = create_asset(usd, "Other", "OTHER0000001")
    create_price(wanted, usd)
    create_price(other, usd)

    response = api.get(
        "/assets/prices",
        {"at_date": AT_DATE.isoformat(), "isins[]": "WANTED000001"},
    )

    assert [item["isin"] for item in response.json()["prices"]] == ["WANTED000001"]


def test_asset_without_isin_returns_null(api: Any, usd: Any) -> None:
    asset = create_asset(usd, "Private Asset")
    create_price(asset, usd)

    response = api.get("/assets/prices", {"at_date": AT_DATE.isoformat()})

    assert response.json()["prices"][0]["isin"] is None


def test_asset_prices_without_type_prefer_mkt_over_md_and_curve(api: Any, usd: Any) -> None:
    asset = create_asset(usd, "Priority Asset")
    create_price(asset, usd, price_type=AssetPrice.Type.CURVE, price="98")
    create_price(asset, usd, price_type=AssetPrice.Type.MD, price="99")
    create_price(asset, usd, price_type=AssetPrice.Type.MKT, price="100")

    response = api.get("/assets/prices", {"at_date": AT_DATE.isoformat()})

    assert [(item["price_type"], item["unit_price"]) for item in response.json()["prices"]] == [
        ("MKT", "100.000000000000")
    ]


def test_asset_prices_without_type_fall_back_to_md(api: Any, usd: Any) -> None:
    asset = create_asset(usd, "MD Asset")
    create_price(asset, usd, price_type=AssetPrice.Type.CURVE, price="98")
    create_price(asset, usd, price_type=AssetPrice.Type.MD, price="99")

    response = api.get("/assets/prices", {"at_date": AT_DATE.isoformat()})

    assert response.json()["prices"][0]["price_type"] == "MD"


def test_asset_prices_without_type_fall_back_to_curve(api: Any, usd: Any) -> None:
    asset = create_asset(usd, "Curve Asset")
    create_price(asset, usd, price_type=AssetPrice.Type.CURVE, price="98")

    response = api.get("/assets/prices", {"at_date": AT_DATE.isoformat()})

    assert response.json()["prices"][0]["price_type"] == "CURVE"


def test_asset_prices_with_explicit_type_do_not_fall_back(api: Any, usd: Any) -> None:
    asset = create_asset(usd, "Strict Asset")
    create_price(asset, usd, price_type=AssetPrice.Type.MKT, price="100")

    response = api.get(
        "/assets/prices",
        {"at_date": AT_DATE.isoformat(), "price_type": "MD"},
    )

    assert response.json()["prices"] == []


def test_asset_without_price_on_exact_date_is_omitted(api: Any, usd: Any) -> None:
    missing = create_asset(usd, "Missing Today")
    available = create_asset(usd, "Available Today")
    create_price(missing, usd, on=date(2026, 12, 5))
    create_price(available, usd)

    response = api.get("/assets/prices", {"at_date": AT_DATE.isoformat()})

    assert [item["asset_id"] for item in response.json()["prices"]] == [str(available.id)]


def test_asset_prices_require_api_key(client: Any, usd: Any) -> None:
    asset = create_asset(usd, "Protected")
    create_price(asset, usd)

    response = client.get("/api/v1/assets/prices", {"at_date": AT_DATE.isoformat()})

    assert response.status_code == 401
