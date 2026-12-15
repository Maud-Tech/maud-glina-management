from decimal import Decimal

import pytest
from django.apps import apps
from django.urls import reverse

from maud.modules.positions.features.close_and_process_day.handler import (
    CloseAndProcessDayCommand,
    execute,
)
from maud.modules.positions.models import DailyClosing
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def _open(setup: object) -> None:
    apps.get_model("transactions", "PolicyProcessingState").objects.create(
        policy=setup.policy,  # type: ignore[attr-defined]
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,  # type: ignore[attr-defined]
    )


def test_successful_close_calculates_metrics_and_opens_next_business_day() -> None:
    setup = create_setup()
    _open(setup)
    ticket = apps.get_model("transactions", "TransactionTicket").objects.create(
        policy=setup.policy,
        transaction_type="CONTRIBUTION",
        operation_date=TODAY,
        settlement_date=TODAY,
        created_by=setup.actor,
        updated_by=setup.actor,
    )
    apps.get_model("transactions", "TransactionLeg").objects.create(
        ticket=ticket,
        account=setup.account,
        asset=setup.cash_asset,
        quantity=Decimal("10000"),
    )

    result = execute(CloseAndProcessDayCommand(setup.actor.id, setup.policy.id))

    state = apps.get_model("transactions", "PolicyProcessingState").objects.get(policy=setup.policy)
    assert result.status == "COMPLETED"
    assert DailyClosing.objects.get(policy=setup.policy, closing_date=TODAY).unit_price == 100
    assert state.processing_date > TODAY
    assert state.status == "OPEN"


def test_failed_close_keeps_current_day_open() -> None:
    setup = create_setup()
    _open(setup)

    result = execute(CloseAndProcessDayCommand(setup.actor.id, setup.policy.id))

    state = apps.get_model("transactions", "PolicyProcessingState").objects.get(policy=setup.policy)
    assert result.status == "FAILED"
    assert state.processing_date == TODAY
    assert state.status == "OPEN"
    assert not DailyClosing.objects.filter(policy=setup.policy).exists()


def test_close_action_is_available_from_ticket_page_and_runs_processing(
    admin_client: object,
) -> None:
    setup = create_setup()
    _open(setup)
    ticket = apps.get_model("transactions", "TransactionTicket").objects.create(
        policy=setup.policy,
        transaction_type="CONTRIBUTION",
        operation_date=TODAY,
        settlement_date=TODAY,
        created_by=setup.actor,
        updated_by=setup.actor,
    )
    apps.get_model("transactions", "TransactionLeg").objects.create(
        ticket=ticket,
        account=setup.account,
        asset=setup.cash_asset,
        quantity=Decimal("10000"),
    )

    page = admin_client.get(  # type: ignore[attr-defined]
        reverse("transactions_list"), {"policy": setup.policy.id}
    )
    response = admin_client.post(  # type: ignore[attr-defined]
        reverse("positions_close_and_process_day", args=[setup.policy.id])
    )

    assert "Fechar e processar o dia" in page.content.decode()
    assert response.status_code == 302
    assert DailyClosing.objects.filter(policy=setup.policy, closing_date=TODAY).exists()
