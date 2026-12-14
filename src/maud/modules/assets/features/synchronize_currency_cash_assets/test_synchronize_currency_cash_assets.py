import uuid
from typing import Any

import pytest
from django.apps import apps
from django.urls import reverse

from maud.modules.assets.features.synchronize_currency_cash_assets.handler import (
    SynchronizeCurrencyCashAssetCommand,
    execute,
    synchronize_all,
)
from maud.modules.assets.models import Asset, CashAsset

pytestmark = pytest.mark.django_db


def currency_model() -> Any:
    return apps.get_model("entities", "Currency")


def test_currency_creation_creates_matching_cash_asset(admin_client: Any) -> None:
    response = admin_client.post(
        reverse("entities_currencies_new"),
        {
            "request_key": str(uuid.uuid4()),
            "main-code": "EUR",
            "main-name": "Euro",
            "main-symbol": "€",
            "main-active": "on",
        },
    )

    cash = CashAsset.objects.select_related("asset").get(currency_id="EUR")
    assert response.status_code == 302
    assert cash.asset.name == "Euro"
    assert cash.asset.short_name == "EUR"
    assert cash.asset.asset_family == "CASH"
    assert cash.asset.currency_id == "EUR"
    assert cash.asset.market_type == "NOT_APPLICABLE"
    assert cash.asset.status == "ACTIVE"


def test_currency_update_syncs_cash_asset_name_and_status(admin_client: Any) -> None:
    currency = currency_model().objects.create(
        code="USD", name="US Dollar", symbol="$", active=True
    )
    execute(SynchronizeCurrencyCashAssetCommand(currency_code="USD"))
    response = admin_client.post(
        reverse("entities_currencies_edit", args=[currency.pk]),
        {
            "request_key": str(uuid.uuid4()),
            "main-code": "USD",
            "main-name": "Dólar americano",
            "main-symbol": "$",
        },
    )

    asset = CashAsset.objects.select_related("asset").get(currency_id="USD").asset
    assert response.status_code == 302
    assert (asset.name, asset.status) == ("Dólar americano", "INACTIVE")


def test_repeated_currency_sync_does_not_duplicate_cash_asset() -> None:
    currency_model().objects.create(code="BRL", name="Real", symbol="R$")

    first = execute(SynchronizeCurrencyCashAssetCommand(currency_code="BRL"))
    second = execute(SynchronizeCurrencyCashAssetCommand(currency_code="BRL"))

    assert first.asset_id == second.asset_id
    assert Asset.objects.filter(asset_family="CASH", currency_id="BRL").count() == 1
    assert CashAsset.objects.filter(currency_id="BRL").count() == 1


def test_existing_currencies_without_cash_assets_are_backfilled() -> None:
    currency_model().objects.bulk_create(
        [
            currency_model()(code="USD", name="US Dollar", symbol="$"),
            currency_model()(code="EUR", name="Euro", symbol="€"),
        ]
    )

    synchronized = synchronize_all()

    assert synchronized == 2
    assert set(CashAsset.objects.values_list("currency_id", flat=True)) == {"USD", "EUR"}


def test_cash_asset_is_not_offered_for_manual_creation(admin_client: Any) -> None:
    response = admin_client.get(reverse("assets_assets_new"))

    assert "CASH" not in {value for value, _label in response.context["variant_choices"]}
    assert "Caixa" not in response.content.decode()
