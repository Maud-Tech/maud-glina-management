from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps
from django.test import Client

from maud.modules.transactions.models import (
    PolicyProcessingState,
    TransactionLeg,
    TransactionTicket,
)
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def open_processing(setup: Any) -> None:
    PolicyProcessingState.objects.create(
        policy=setup.policy,
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,
    )


def create_trade(setup: Any, asset: Any, locator: str) -> TransactionTicket:
    ticket = TransactionTicket.objects.create(
        policy=setup.policy,
        transaction_type="BUY",
        operation_date=TODAY,
        settlement_date=TODAY,
        source_locator=locator,
        created_by=setup.actor,
        updated_by=setup.actor,
    )
    TransactionLeg.objects.create(
        ticket=ticket,
        account=setup.account,
        asset=asset,
        quantity=Decimal("10"),
        unit_price=Decimal("10"),
        financial_amount=Decimal("100"),
    )
    TransactionLeg.objects.create(
        ticket=ticket,
        account=setup.account,
        asset=setup.cash_asset,
        quantity=Decimal("-100"),
        financial_amount=Decimal("100"),
    )
    return ticket


def trade_form(setup: Any, **changes: str) -> dict[str, str]:
    data = {
        "transaction_type": "BUY",
        "operation_date": TODAY.isoformat(),
        "settlement_date": TODAY.isoformat(),
        "quotation_date": "",
        "policy_share_quantity": "",
        "observation": "",
        "source_provider": "",
        "source_locator": "adaptive",
        "leg_1_account": str(setup.account.id),
        "leg_1_asset": str(setup.asset.id),
        "leg_1_quantity": "100",
        "leg_1_unit_price": "",
        "leg_1_financial_amount": "1000",
        "leg_2_account": str(setup.account.id),
        "leg_2_asset": "",
        "leg_2_quantity": "",
        "leg_2_unit_price": "",
        "leg_2_financial_amount": "",
    }
    data.update(changes)
    return data


def test_ticket_list_filters_by_multiple_selected_assets(admin_client: Client) -> None:
    setup = create_setup()
    open_processing(setup)
    create_trade(setup, setup.asset, "equity")
    create_trade(setup, setup.open_fund_asset, "fund")

    response = admin_client.get(
        "/transactions/",
        {
            "policy": str(setup.policy.id),
            "asset": [str(setup.asset.id), str(setup.open_fund_asset.id)],
        },
    )

    page = response.content.decode()
    assert "EXAMPLE" in page
    assert "OPEN FUND" in page
    assert page.count('name="asset"') == 2


def test_manual_ticket_form_excludes_policy_contribution_and_redemption(
    admin_client: Client,
) -> None:
    setup = create_setup()
    open_processing(setup)

    page = admin_client.get(f"/transactions/new/?policy={setup.policy.id}").content.decode()

    assert 'data-ticket-type-option="BUY"' in page
    assert 'data-ticket-type-option="CONTRIBUTION"' not in page
    assert 'data-ticket-type-option="REDEMPTION"' not in page


def test_ticket_form_adapts_fields_to_selected_asset_family(admin_client: Client) -> None:
    setup = create_setup()
    open_processing(setup)

    page = admin_client.get(f"/transactions/new/?policy={setup.policy.id}").content.decode()

    assert "data-ticket-form" in page
    assert "data-quotation-field" in page
    assert "data-trade-values" in page
    assert "data-available-position" in page


def test_trade_form_calculates_unit_price_from_quantity_and_financial_amount(
    admin_client: Client,
) -> None:
    setup = create_setup()
    open_processing(setup)

    response = admin_client.post(f"/transactions/new/?policy={setup.policy.id}", trade_form(setup))

    asset_leg = TransactionLeg.objects.get(asset=setup.asset)
    assert response.status_code == 302
    assert asset_leg.unit_price == Decimal("10.000000000000")
    assert asset_leg.financial_amount == Decimal("1000")


def test_asset_search_matches_identifier_and_returns_rich_metadata(admin_client: Client) -> None:
    setup = create_setup()
    asset_identifier = apps.get_model("assets", "AssetIdentifier")
    asset_identifier.objects.create(
        asset=setup.asset,
        identifier_type="ISIN",
        value="US0000000001",
        is_primary=True,
    )

    response = admin_client.get("/transactions/assets/search/", {"q": "US0000000001"})

    item = response.json()["results"][0]
    assert item["id"] == str(setup.asset.id)
    assert item["family"] == "EQUITY"
    assert item["currency"] == "USD"
    assert item["identifiers"] == [{"type": "ISIN", "value": "US0000000001"}]
