from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps
from django.test import Client

from maud.modules.positions.features.preview_daily_processing.handler import (
    PreviewDailyProcessingQuery,
    execute,
)
from maud.modules.transactions.models import (
    PolicyProcessingState,
    TransactionLeg,
    TransactionTicket,
)
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def open_day(setup: Any) -> None:
    PolicyProcessingState.objects.create(
        policy=setup.policy,
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,
    )


def ticket_with_asset(setup: Any, *, quotation: bool = False) -> None:
    asset = setup.open_fund_asset if quotation else setup.asset
    ticket = TransactionTicket.objects.create(
        policy=setup.policy,
        transaction_type="BUY",
        operation_date=TODAY,
        quotation_date=TODAY if quotation else None,
        settlement_date=TODAY,
        created_by=setup.actor,
        updated_by=setup.actor,
    )
    TransactionLeg.objects.create(
        ticket=ticket,
        account=setup.account,
        asset=asset,
        quantity=None if quotation else Decimal("10"),
        quantity_origin="CALCULATED" if quotation else "INFORMED",
        financial_amount=Decimal("100"),
    )


def test_processing_page_shows_open_day_preflight(admin_client: Client) -> None:
    setup = create_setup()
    open_day(setup)

    response = admin_client.get(f"/processing/?policy={setup.policy.id}")

    assert response.status_code == 200
    content = response.content.decode()
    assert "Processamento" in content
    assert "11/12/2026" in content
    assert "Aberto" in content


def test_processing_page_lists_operation_quotation_and_settlement_effects(
    admin_client: Client,
) -> None:
    setup = create_setup()
    open_day(setup)
    ticket_with_asset(setup, quotation=True)

    response = admin_client.get(f"/processing/?policy={setup.policy.id}")

    content = response.content.decode()
    assert "OPERATION" in content
    assert "QUOTATION" in content
    assert "SETTLEMENT" in content
    assert "OPEN FUND" in content


def test_processing_page_blocks_run_when_required_price_is_missing() -> None:
    setup = create_setup()
    open_day(setup)
    ticket_with_asset(setup, quotation=True)

    preview = execute(PreviewDailyProcessingQuery(setup.policy.id))

    assert preview.blockers == ("OPEN FUND: nenhum preço positivo encontrado.",)


def test_processing_page_allows_run_with_stale_price_warning() -> None:
    setup = create_setup()
    open_day(setup)
    ticket_with_asset(setup)
    apps.get_model("assets", "AssetPrice").objects.create(
        asset=setup.asset,
        price_date=TODAY - timedelta(days=1),
        price=Decimal("10"),
        currency=setup.asset.currency,
        price_type="MKT",
    )

    preview = execute(PreviewDailyProcessingQuery(setup.policy.id))

    assert preview.blockers == ()
    assert preview.warnings == ("EXAMPLE: usando preço de 10/12/2026.",)
