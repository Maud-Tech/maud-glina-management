from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps
from django.contrib.auth import get_user_model

from maud.modules.positions.models import ClosedPosition, DailyClosing, ProcessingRun

pytestmark = pytest.mark.django_db
TODAY = date(2026, 12, 15)


def create_position_setup() -> tuple[Any, Any, Any]:
    currency = apps.get_model("entities", "Currency").objects.create(
        code="USD", name="US Dollar", symbol="US$"
    )
    entity_model = apps.get_model("entities", "Entity")
    insurer = entity_model.objects.create(entity_kind="COMPANY", display_name="Insurer")
    custodian_entity = entity_model.objects.create(entity_kind="COMPANY", display_name="Custodian")
    custodian = apps.get_model("providers", "ServiceProvider").objects.create(
        entity=custodian_entity, roles=["CUSTODIAN"]
    )
    product = apps.get_model("products", "Product").objects.create(
        code="202612000001", name="Global", base_currency=currency
    )
    policy = apps.get_model("products", "Policy").objects.create(
        product=product,
        policy_number="POL-1",
        insurer_entity=insurer,
        currency=currency,
        effective_from=TODAY,
    )
    account = apps.get_model("accounts", "PolicyAccount").objects.create(
        policy=policy,
        account_type="CUSTODY",
        external_id="ACC-1",
        custodian=custodian,
        currency=currency,
        executed_by="CUSTODIAN",
        order_channel="API",
        status="ACTIVE",
        statement_source="API",
        statement_frequency="DAILY",
        asset_identifier="ISIN",
    )
    asset = apps.get_model("assets", "Asset").objects.create(
        asset_family="EQUITY",
        name="Example Equity",
        short_name="EXAMPLE",
        currency=currency,
        market_type="LISTED",
    )
    return policy, account, asset


def test_product_positions_returns_closing_account_and_market_value(api: Any) -> None:
    policy, account, asset = create_position_setup()
    actor = get_user_model().objects.create_user(username="operator")
    run = ProcessingRun.objects.create(
        policy=policy,
        mode="NORMAL",
        start_date=TODAY,
        target_date=TODAY,
        status="COMPLETED",
        last_completed_date=TODAY,
        created_by=actor,
    )
    closing = DailyClosing.objects.create(
        policy=policy,
        run=run,
        closing_date=TODAY,
        status="FINAL",
        net_asset_value=Decimal("1100"),
        share_quantity=Decimal("10"),
        unit_price=Decimal("110"),
    )
    ClosedPosition.objects.create(
        closing=closing,
        account=account,
        asset=asset,
        position_date=TODAY,
        open_date=TODAY,
        quantity=Decimal("100"),
        open_price=Decimal("10"),
        current_price=Decimal("11"),
        price_type="MKT",
        price_reference_date=TODAY,
    )

    response = api.get("/products/202612000001/positions", {"at_date": TODAY.isoformat()})

    assert response.status_code == 200
    body = response.json()
    assert body["policy_number"] == "POL-1"
    assert body["closing"]["net_asset_value"] == "1100.000000000000"
    assert body["totals"]["invested_value"] == "1100.000000000000"
    assert body["positions"][0]["account_external_id"] == "ACC-1"
    assert body["positions"][0]["custodian_name"] == "Custodian"
    assert body["positions"][0]["market_value"] == "1100.000000000000"
