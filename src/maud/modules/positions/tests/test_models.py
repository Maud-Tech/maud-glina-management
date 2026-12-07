from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps
from django.db import IntegrityError, transaction

from maud.modules.positions.models import ClosedPosition

pytestmark = pytest.mark.django_db
TODAY = date(2026, 12, 7)


@pytest.fixture
def usd() -> Any:
    return apps.get_model("entities", "Currency").objects.create(
        code="USD", name="US Dollar", symbol="US$"
    )


def company(name: str) -> Any:
    return apps.get_model("entities", "Entity").objects.create(
        entity_kind="COMPANY", display_name=name
    )


def custodian(name: str) -> Any:
    return apps.get_model("providers", "ServiceProvider").objects.create(
        entity=company(name), roles=["CUSTODIAN"]
    )


@pytest.fixture
def policy(usd: Any) -> Any:
    product = apps.get_model("products", "Product").objects.create(
        code="202612000001",
        name="Policy Product",
        base_currency=usd,
        status="ACTIVE",
    )
    return apps.get_model("products", "Policy").objects.create(
        product=product,
        policy_number="POLICY-001",
        insurer_entity=company("Example Insurer"),
        currency=usd,
        effective_from=TODAY,
        status="ACTIVE",
    )


def create_account(policy: Any, usd: Any, provider: Any, external_id: str) -> Any:
    return apps.get_model("accounts", "PolicyAccount").objects.create(
        policy=policy,
        account_type="CUSTODY",
        external_id=external_id,
        custodian=provider,
        currency=usd,
        executed_by="CUSTODIAN",
        order_channel="API",
        effective_from=TODAY,
        status="ACTIVE",
        statement_source="API",
        statement_frequency="DAILY",
        asset_identifier="ISIN",
    )


@pytest.fixture
def account(policy: Any, usd: Any) -> Any:
    return create_account(policy, usd, custodian("First Custodian"), "ACCOUNT-001")


@pytest.fixture
def asset(usd: Any) -> Any:
    return apps.get_model("assets", "Asset").objects.create(
        asset_family="EQUITY",
        name="Example Equity",
        short_name="EQUITY",
        currency=usd,
        market_type="LISTED",
        status="ACTIVE",
    )


def create_position(account: Any, asset: Any, **changes: object) -> ClosedPosition:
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


def test_position_belongs_to_policy_through_account(account: Any, asset: Any, policy: Any) -> None:
    position = create_position(account, asset)

    assert position.account.policy_id == policy.id
    assert ClosedPosition.objects.filter(account__policy=policy).get() == position


def test_same_asset_in_different_accounts_keeps_independent_positions(
    account: Any, asset: Any, policy: Any, usd: Any
) -> None:
    second_account = create_account(policy, usd, account.custodian, "ACCOUNT-002")

    first = create_position(account, asset)
    second = create_position(second_account, asset)

    assert first.account_id != second.account_id
    assert ClosedPosition.objects.filter(asset=asset, position_date=TODAY).count() == 2


def test_same_asset_in_different_custodians_keeps_independent_positions(
    account: Any, asset: Any, policy: Any, usd: Any
) -> None:
    second_account = create_account(policy, usd, custodian("Second Custodian"), "ACCOUNT-001")

    create_position(account, asset)
    create_position(second_account, asset)

    custodian_ids = set(
        ClosedPosition.objects.filter(asset=asset).values_list("account__custodian_id", flat=True)
    )
    assert custodian_ids == {account.custodian_id, second_account.custodian_id}


def test_position_is_unique_per_account_asset_lot_and_date(account: Any, asset: Any) -> None:
    create_position(account, asset)

    with pytest.raises(IntegrityError), transaction.atomic():
        create_position(account, asset, quantity=Decimal("200.000000000000"))


def test_position_factor_must_be_positive(account: Any, asset: Any) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        create_position(account, asset, position_factor=Decimal("0"))


def test_cash_position_uses_account_and_cash_asset(account: Any, usd: Any) -> None:
    cash_asset = apps.get_model("assets", "Asset").objects.create(
        asset_family="CASH",
        name="US Dollar Cash",
        short_name="USD",
        currency=usd,
        market_type="NOT_APPLICABLE",
        status="ACTIVE",
    )
    apps.get_model("assets", "CashAsset").objects.create(asset=cash_asset, currency=usd)

    position = create_position(
        account,
        cash_asset,
        open_price=Decimal("1.000000000000"),
        current_price=Decimal("1.000000000000"),
        price_type="",
    )

    assert position.account_id == account.id
    assert position.asset.cash_details.currency_id == "USD"
    assert position.current_price == Decimal("1.000000000000")
