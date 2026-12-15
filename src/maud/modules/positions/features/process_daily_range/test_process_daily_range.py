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
    assert set(DailyClosing.objects.values_list("status", flat=True)) == {"FINAL"}
    assert list(
        apps.get_model("products", "PolicyPrice")
        .objects.order_by("reference_date")
        .values_list("reference_date", "status")
    ) == [
        (TODAY, "FINAL"),
        (TODAY + timedelta(days=3), "FINAL"),
        (TODAY + timedelta(days=4), "FINAL"),
        (TODAY + timedelta(days=5), "PRELIMINARY"),
    ]


def test_reprocessing_rewinds_cursor_and_rebuilds_only_through_target() -> None:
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
    assert DailyClosing.objects.count() == 2
    assert list(
        DailyClosing.objects.order_by("closing_date").values_list("net_asset_value", flat=True)
    ) == [Decimal("12000"), Decimal("12000")]
    assert not DailyClosing.objects.filter(id=third.id).exists()
    state = apps.get_model("transactions", "PolicyProcessingState").objects.get(policy=setup.policy)
    assert state.processing_date == TODAY + timedelta(days=4)
    assert state.status == "OPEN"
    assert (
        apps.get_model("products", "PolicyPrice")
        .objects.get(reference_date=TODAY + timedelta(days=4))
        .status
        == "PRELIMINARY"
    )


def test_reprocessing_failure_leaves_failed_day_open_and_discards_later_days() -> None:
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
    assert len(current_ids) == 1
    assert current_ids[0] != original_ids[0]
    state = apps.get_model("transactions", "PolicyProcessingState").objects.get(policy=setup.policy)
    assert state.processing_date == monday
    assert state.status == "OPEN"
    assert list(DailyClosing.objects.values_list("closing_date", flat=True)) == [TODAY]
    prices = apps.get_model("products", "PolicyPrice").objects
    assert prices.get(reference_date=TODAY).status == "FINAL"
    assert prices.get(reference_date=monday).status == "PRELIMINARY"


def test_failure_on_first_day_leaves_no_closed_date() -> None:
    setup = create_setup()
    open_day(setup)
    contribution(setup)
    execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=TODAY,
        )
    )
    redemption = apps.get_model("transactions", "TransactionTicket").objects.create(
        policy=setup.policy,
        transaction_type="REDEMPTION",
        operation_date=TODAY,
        settlement_date=TODAY,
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
            target_date=TODAY,
            reason="Corrigir primeiro dia",
        )
    )

    state = apps.get_model("transactions", "PolicyProcessingState").objects.get(policy=setup.policy)
    assert run.status == "FAILED"
    assert state.processing_date == TODAY
    assert state.status == "OPEN"
    assert not DailyClosing.objects.exists()
    assert not apps.get_model("products", "PolicyPrice").objects.exists()
