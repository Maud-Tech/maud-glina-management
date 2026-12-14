from datetime import date

import pytest
from django.apps import apps
from django.test import Client, override_settings

pytestmark = pytest.mark.django_db


@override_settings(MAUD_API_KEYS=["gateway-key"])
def test_shareholder_reads_explicit_temporary_default_price(client: Client) -> None:
    Currency = apps.get_model("entities", "Currency")
    Entity = apps.get_model("entities", "Entity")
    Product = apps.get_model("products", "Product")
    Policy = apps.get_model("products", "Policy")
    usd = Currency.objects.create(code="USD", name="US Dollar", symbol="US$")
    insurer = Entity.objects.create(entity_kind="COMPANY", display_name="Insurer")
    product = Product.objects.create(code="202612000001", name="Policy A", base_currency=usd)
    Policy.objects.create(
        product=product,
        policy_number="POL-1",
        insurer_entity=insurer,
        currency=usd,
        effective_from=date(2026, 12, 1),
    )

    response = client.get(
        "/api/v1/policies/202612000001/price",
        {"on": "2026-12-04", "currency": "USD"},
        headers={"X-Api-Key": "gateway-key"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "product_code": "202612000001",
        "unit_price": "10.000000000000",
        "currency": "USD",
        "reference_date": "2026-12-04",
        "version": None,
        "status": "PRELIMINARY",
        "is_default": True,
    }
