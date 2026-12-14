from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps

from maud.modules.assets.models import Asset, AssetIdentifier, AssetPrice

pytestmark = pytest.mark.django_db


def test_price_page_lists_and_filters_asset_prices(admin_client: Any) -> None:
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
    AssetPrice.objects.create(
        asset=asset,
        price_date=date(2026, 12, 14),
        price=Decimal("100.25"),
        currency=usd,
        price_type="MKT",
    )

    response = admin_client.get("/assets/prices/", {"q": "US0000000001", "type": "MKT"})

    page = response.content.decode()
    assert response.status_code == 200
    assert "US Treasury" in page
    assert "US0000000001" in page
    assert "Baixar modelo XLSX" in page


def test_price_template_can_be_downloaded(admin_client: Any) -> None:
    response = admin_client.get("/assets/prices/template/")

    assert response.status_code == 200
    assert "modelo-importacao-precos.xlsx" in response["Content-Disposition"]
