"""Garantir ativo e preços: cria pela slice da tela o que falta e só compara o que já existe."""

from datetime import date
from decimal import Decimal

import pytest
from django.apps import apps

from maud.modules.assets.features.ensure_asset.handler import (
    AssetData,
    PriceData,
    ensure_asset,
    ensure_prices,
)
from maud.modules.assets.models import Asset, AssetPrice

pytestmark = pytest.mark.django_db

ACTOR = 1
QQQ = AssetData(
    identifier_type="INTERNAL",
    identifier="QQQ_US",
    name="Invesco Qqq Trust",
    short_name="QQQ_US",
    currency="USD",
    market_type="LISTED",
    generic_type="EQUITY",
)


@pytest.fixture(autouse=True)
def usd() -> None:
    apps.get_model("entities", "Currency").objects.create(code="USD", name="Dollar", symbol="$")


def price(day: date, value: str) -> PriceData:
    return PriceData("INTERNAL", "QQQ_US", day, Decimal(value), "USD")


def test_missing_generic_asset_is_created_with_primary_identifier() -> None:
    done = ensure_asset(QQQ, ACTOR)

    asset = Asset.objects.get(pk=done.id)
    assert done.created
    assert asset.asset_family == Asset.Family.GENERIC
    assert asset.generic_details.generic_type == "EQUITY"
    identifier = asset.identifiers.get()
    assert (identifier.identifier_type, identifier.value, identifier.is_primary) == (
        "INTERNAL",
        "QQQ_US",
        True,
    )


def test_existing_asset_found_by_identifier_is_only_compared() -> None:
    first = ensure_asset(QQQ, ACTOR)

    again = ensure_asset(AssetData(**{**QQQ.__dict__, "name": "Outro nome"}), ACTOR)

    assert not again.created and again.id == first.id
    assert Asset.objects.get(pk=first.id).name == "Invesco Qqq Trust"
    assert again.differences == ("name: gravado 'Invesco Qqq Trust', arquivo 'Outro nome'",)


def test_only_missing_prices_are_imported_and_changed_ones_reported() -> None:
    ensure_asset(QQQ, ACTOR)
    ensure_prices((price(date(2026, 10, 30), "690.49"),))

    done = ensure_prices((price(date(2026, 10, 30), "700"), price(date(2026, 11, 30), "658.15")))

    assert (done.created, done.existing) == (1, 1)
    assert done.differences == (
        "preço QQQ_US 2026-10-30 MKT: gravado 690.490000000000, arquivo 700",
    )
    stored = AssetPrice.objects.get(price_date=date(2026, 10, 30))
    assert stored.price == Decimal("690.49")
