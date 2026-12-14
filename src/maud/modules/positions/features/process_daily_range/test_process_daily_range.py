from datetime import timedelta
from decimal import Decimal

import pytest
from django.apps import apps

from maud.modules.positions.features.process_daily_range.handler import (
    ProcessDailyRangeCommand,
    execute,
)
from maud.modules.positions.models import DailyClosing
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def contribution(setup: object, amount: str = "10000") -> None:
    ticket = apps.get_model("transactions", "TransactionTicket").objects.create(
        policy=setup.policy,  # type: ignore[attr-defined]
        transaction_type="CONTRIBUTION",
        operation_date=TODAY,
        settlement_date=TODAY,
        created_by=setup.actor,  # type: ignore[attr-defined]
        updated_by=setup.actor,  # type: ignore[attr-defined]
    )
    apps.get_model("transactions", "TransactionLeg").objects.create(
        ticket=ticket,
        account=setup.account,  # type: ignore[attr-defined]
        asset=setup.cash_asset,  # type: ignore[attr-defined]
        quantity=Decimal(amount),
    )


def open_day(setup: object) -> None:
    apps.get_model("transactions", "PolicyProcessingState").objects.create(
        policy=setup.policy,  # type: ignore[attr-defined]
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,  # type: ignore[attr-defined]
    )


def test_normal_run_processes_each_business_day_and_advances_cursor() -> None:
    setup = create_setup()
    open_day(setup)
    contribution(setup)

    run = execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=TODAY + timedelta(days=4),
        )
    )

    assert run.status == "COMPLETED"
    assert list(
        DailyClosing.objects.order_by("closing_date").values_list(
            "net_asset_value", "share_quantity", "unit_price"
        )
    ) == [
        (Decimal("10000"), Decimal("100"), Decimal("100")),
        (Decimal("10000"), Decimal("100"), Decimal("100")),
        (Decimal("10000"), Decimal("100"), Decimal("100")),
    ]
    state = apps.get_model("transactions", "PolicyProcessingState").objects.get(policy=setup.policy)
    assert state.processing_date == TODAY + timedelta(days=5)
    assert state.status == "OPEN"


def test_reprocessing_replaces_only_requested_days_without_versions() -> None:
    setup = create_setup()
    open_day(setup)
    contribution(setup)
    execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=TODAY + timedelta(days=4),
        )
    )
    third = DailyClosing.objects.order_by("closing_date").last()
    assert third is not None
    leg = setup.policy.transaction_tickets.get().legs.get()
    leg.quantity = Decimal("12000")
    leg.save(update_fields=["quantity"])

    run = execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            start_date=TODAY,
            target_date=TODAY + timedelta(days=3),
            reason="Correção do aporte",
        )
    )

    assert run.status == "COMPLETED"
    assert DailyClosing.objects.count() == 3
    assert list(
        DailyClosing.objects.order_by("closing_date").values_list("net_asset_value", flat=True)
    ) == [Decimal("12000"), Decimal("12000"), Decimal("10000")]
    current_third = DailyClosing.objects.order_by("closing_date").last()
    assert current_third is not None
    assert current_third.id == third.id


def test_reprocessing_stops_at_failure_and_preserves_that_day_and_later_days() -> None:
    setup = create_setup()
    open_day(setup)
    contribution(setup)
    execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=TODAY + timedelta(days=4),
        )
    )
    original_ids = list(DailyClosing.objects.order_by("closing_date").values_list("id", flat=True))
    monday = TODAY + timedelta(days=3)
    redemption = apps.get_model("transactions", "TransactionTicket").objects.create(
        policy=setup.policy,
        transaction_type="REDEMPTION",
        operation_date=monday,
        settlement_date=monday,
        created_by=setup.actor,
        updated_by=setup.actor,
    )
    apps.get_model("transactions", "TransactionLeg").objects.create(
        ticket=redemption,
        account=setup.account,
        asset=setup.cash_asset,
        quantity=Decimal("-20000"),
    )

    run = execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            start_date=TODAY,
            target_date=TODAY + timedelta(days=4),
            reason="Teste de interrupção",
        )
    )

    current_ids = list(DailyClosing.objects.order_by("closing_date").values_list("id", flat=True))
    assert run.status == "FAILED"
    assert run.failed_date == monday
    assert run.last_completed_date == TODAY
    assert current_ids[0] != original_ids[0]
    assert current_ids[1:] == original_ids[1:]
