from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.apps import apps

from maud.modules.products.models import PolicyPrice
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


def test_partner_reads_only_effective_policy_price_version(
    api: ApiClient,
) -> None:
    Currency = apps.get_model("entities", "Currency")
    Entity = apps.get_model("entities", "Entity")
    Product = apps.get_model("products", "Product")
    Policy = apps.get_model("products", "Policy")
    usd = Currency.objects.create(code="USD", name="US Dollar", symbol="US$")
    insurer = Entity.objects.create(entity_kind="COMPANY", display_name="Insurer")
    product = Product.objects.create(code="202612000001", name="Policy A", base_currency=usd)
    policy = Policy.objects.create(
        product=product,
        policy_number="POL-1",
        insurer_entity=insurer,
        currency=usd,
        effective_from=date(2026, 12, 1),
    )
    today = date(2026, 12, 4)
    for reference_date, version, unit_price, status in [
        (today - timedelta(days=1), 1, "9", "PRELIMINARY"),
        (today, 1, "10", "PRELIMINARY"),
        (today, 2, "11", "FINAL"),
    ]:
        PolicyPrice.objects.create(
            policy_id=policy.id,
            reference_date=reference_date,
            version=version,
            unit_price=Decimal(unit_price),
            status=status,
        )

    response = api.get(
        "/policies/202612000001/prices",
        {
            "start_date": (today - timedelta(days=1)).isoformat(),
            "end_date": today.isoformat(),
        },
    )

    assert response.status_code == 200
    assert [(item["reference_date"], item["version"]) for item in response.json()["prices"]] == [
        ((today - timedelta(days=1)).isoformat(), 1),
        (today.isoformat(), 2),
    ]
