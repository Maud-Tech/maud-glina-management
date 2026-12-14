from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps

from maud.modules.assets.features.import_asset_prices.handler import (
    PriceImportError,
    PriceRow,
    execute,
)
from maud.modules.assets.models import Asset, AssetIdentifier, AssetPrice

pytestmark = pytest.mark.django_db


def setup_asset() -> tuple[Any, Asset]:
    currency_model = apps.get_model("entities", "Currency")
    usd = currency_model.objects.create(code="USD", name="US Dollar", symbol="US$")
    asset = Asset.objects.create(
        name="US Treasury",
        short_name="UST",
        currency=usd,
        asset_family="DEBT",
        market_type="OTC",
    )
    AssetIdentifier.objects.create(
        asset=asset, identifier_type="ISIN", value="US0000000001", is_primary=True
    )
    return usd, asset


def row(number: int = 2, *, price_type: str = "MKT", price: str = "100.25") -> PriceRow:
    return PriceRow(
        row_number=number,
        identifier_type="ISIN",
        identifier="US0000000001",
        price_date=date(2026, 12, 14),
        price_type=price_type,
        price=Decimal(price),
        currency="USD",
    )


def test_imports_all_valid_prices() -> None:
    _, asset = setup_asset()

    assert execute((row(), row(3, price_type="MD"))) == 2
    assert set(AssetPrice.objects.filter(asset=asset).values_list("price_type", flat=True)) == {
        "MKT",
        "MD",
    }


def test_rejects_the_entire_batch_when_one_row_is_invalid() -> None:
    setup_asset()

    with pytest.raises(PriceImportError, match="Arquivo de preços inválido"):
        execute((row(), row(3, price_type="INVALID")))

    assert not AssetPrice.objects.exists()


def test_rejects_existing_price_without_overwriting() -> None:
    usd, asset = setup_asset()
    existing = AssetPrice.objects.create(
        asset=asset,
        price_date=date(2026, 12, 14),
        price=Decimal("99"),
        currency=usd,
        price_type="MKT",
    )

    with pytest.raises(PriceImportError) as error:
        execute((row(price="101"),))

    existing.refresh_from_db()
    assert "já existe preço" in error.value.errors[0]
    assert existing.price == Decimal("99")


def test_rejects_non_finite_price() -> None:
    setup_asset()

    with pytest.raises(PriceImportError) as error:
        execute((row(price="NaN"),))

    assert "número finito" in error.value.errors[0]
    assert not AssetPrice.objects.exists()
