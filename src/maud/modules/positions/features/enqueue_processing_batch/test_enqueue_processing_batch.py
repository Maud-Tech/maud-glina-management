from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps
from django.urls import reverse

from maud.modules.positions.jobs import process_queued_runs
from maud.modules.positions.models import DailyClosing, ProcessingRun
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def test_selected_policy_is_queued_and_processed_by_worker(admin_client: Any) -> None:
    setup = create_setup()
    apps.get_model("transactions", "PolicyProcessingState").objects.create(
        policy=setup.policy,
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,
    )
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

    response = admin_client.post(
        reverse("positions_enqueue_batch"),
        {
            "mode": "NORMAL",
            "policy_ids": [str(setup.policy.id)],
            "target_date": TODAY.isoformat(),
        },
    )

    assert response.status_code == 302
    run = ProcessingRun.objects.get(policy=setup.policy)
    assert run.status == "QUEUED"

    process_queued_runs()

    run.refresh_from_db()
    assert run.status == "COMPLETED"
    assert DailyClosing.objects.filter(policy=setup.policy, closing_date=TODAY).exists()


def test_queue_page_shows_unified_calendar_columns(admin_client: Any) -> None:
    create_setup()

    page = admin_client.get(reverse("positions_daily_processing")).content.decode()

    assert "Fechada até" in page
    assert "Dia aberto" in page
    assert "Dias pendentes" in page
    assert "Reprocessar" in page
