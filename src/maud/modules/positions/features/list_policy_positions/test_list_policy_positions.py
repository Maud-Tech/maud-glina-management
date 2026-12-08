from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps
from django.test import Client, override_settings

from maud.modules.positions.features.list_policy_positions.handler import (
    ListPolicyPositionsQuery,
    execute,
)
from maud.modules.positions.models import ClosedPosition
from maud.shared.errors import NotFoundError

pytestmark = pytest.mark.django_db
TODAY = date(2026, 12, 7)


@pytest.fixture
def setup() -> tuple[Any, Any, Any, Any]:
    Currency = apps.get_model("entities", "Currency")
    Entity = apps.get_model("entities", "Entity")
    provider_model = apps.get_model("providers", "ServiceProvider")
    Product = apps.get_model("products", "Product")
    Policy = apps.get_model("products", "Policy")
    account_model = apps.get_model("accounts", "PolicyAccount")
    Asset = apps.get_model("assets", "Asset")
    usd = Currency.objects.create(code="USD", name="US Dollar", symbol="US$")
    insurer = Entity.objects.create(entity_kind="COMPANY", display_name="Insurer")
    custodian_entity = Entity.objects.create(entity_kind="COMPANY", display_name="Custodian")
    custodian = provider_model.objects.create(entity=custodian_entity, roles=["CUSTODIAN"])
    product = Product.objects.create(code="202612000001", name="Policy A", base_currency=usd)
    policy = Policy.objects.create(
        product=product,
        policy_number="POL-1",
        insurer_entity=insurer,
        currency=usd,
        effective_from=TODAY,
    )
    account = account_model.objects.create(
        policy=policy,
        account_type="CUSTODY",
        external_id="ACC-1",
        custodian=custodian,
        currency=usd,
        executed_by="CUSTODIAN",
        order_channel="API",
        effective_from=TODAY,
        status="ACTIVE",
        statement_source="API",
        statement_frequency="DAILY",
        asset_identifier="ISIN",
    )
    asset = Asset.objects.create(
        asset_family="EQUITY",
        name="Example Equity",
        short_name="EXAMPLE",
        currency=usd,
        market_type="LISTED",
    )
    apps.get_model("assets", "AssetIdentifier").objects.create(
        asset=asset, identifier_type="ISIN", value="BRTEST000001", is_primary=True
    )
    return policy, account, asset, usd


def save_position(account: Any, asset: Any, **changes: object) -> ClosedPosition:
    values: dict[str, object] = {
        "account": account,
        "asset": asset,
        "position_date": TODAY,
        "open_date": TODAY,
        "quantity": Decimal("100.000000000000"),
        "open_price": Decimal("10.000000000000"),
        "current_price": Decimal("11.000000000000"),
        "price_type": "MKT",
        "price_reference_date": TODAY,
    }
    values.update(changes)
    return ClosedPosition.objects.create(**values)


def test_policy_positions_return_exact_date_and_asset_registration(setup: tuple[Any, ...]) -> None:
    _, account, asset, _ = setup
    save_position(account, asset)
    save_position(
        account,
        asset,
        position_date=TODAY - timedelta(days=1),
        open_date=TODAY - timedelta(days=1),
    )

    result = execute(ListPolicyPositionsQuery("202612000001", TODAY))

    assert len(result.positions) == 1
    assert result.positions[0].quantity == Decimal("100.000000000000")
    assert result.positions[0].asset.identifiers[0].value == "BRTEST000001"


def test_policy_positions_preserve_accounts_and_lots(setup: tuple[Any, ...]) -> None:
    policy, account, asset, usd = setup
    second = apps.get_model("accounts", "PolicyAccount").objects.create(
        policy=policy,
        account_type="CUSTODY",
        external_id="ACC-2",
        custodian=account.custodian,
        currency=usd,
        executed_by="CUSTODIAN",
        order_channel="API",
        effective_from=TODAY,
        status="ACTIVE",
        statement_source="API",
        statement_frequency="DAILY",
        asset_identifier="ISIN",
    )
    save_position(account, asset)
    save_position(second, asset)
    save_position(account, asset, open_date=TODAY - timedelta(days=1))

    result = execute(ListPolicyPositionsQuery("202612000001", TODAY))

    assert len(result.positions) == 3
    assert {item.account_id for item in result.positions} == {account.id, second.id}


def test_policy_without_positions_returns_empty_list(setup: tuple[Any, ...]) -> None:
    result = execute(ListPolicyPositionsQuery("202612000001", TODAY))
    assert result.positions == []


def test_unknown_policy_positions_is_rejected_with_404() -> None:
    with pytest.raises(NotFoundError) as error:
        execute(ListPolicyPositionsQuery("missing", TODAY))
    assert error.value.code == "policy_not_found"


@override_settings(MAUD_API_KEYS=["gateway-key"])
def test_policy_positions_endpoint_returns_twelve_decimals(
    client: Client, setup: tuple[Any, ...]
) -> None:
    _, account, asset, _ = setup
    save_position(account, asset)
    response = client.get(
        "/api/v1/policies/202612000001/positions",
        {"at_date": TODAY.isoformat()},
        headers={"X-Api-Key": "gateway-key"},
    )
    assert response.status_code == 200
    assert response.json()["positions"][0]["quantity"] == "100.000000000000"
