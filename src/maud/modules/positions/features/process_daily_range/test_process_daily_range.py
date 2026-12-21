from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps

from maud.modules.positions.features.process_daily_range.handler import (
    ProcessDailyRangeCommand,
    execute,
)
from maud.modules.positions.features.schedule_cost_payment.handler import (
    ScheduleCostPaymentCommand,
)
from maud.modules.positions.features.schedule_cost_payment.handler import (
    execute as schedule_payment,
)
from maud.modules.positions.models import CostPayable, DailyClosing, DailyCostAccrual
from maud.modules.transactions.tests.factories import TODAY, create_setup
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db


def contribution(setup: Any, amount: str = "10000") -> None:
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
        quantity=Decimal(amount),
    )


def open_day(setup: Any) -> None:
    apps.get_model("transactions", "PolicyProcessingState").objects.create(
        policy=setup.policy,
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,
    )


def account_cost(setup: Any, *, payment_account: bool = False) -> None:
    account = setup.account
    apps.get_model("accounts", "FeeSchedule").objects.create(
        account=account,
        provider_id=account.custodian_id,
        version=1,
        effective_from=TODAY,
        currency_id="USD",
        variable_rate_pct=Decimal("1"),
        fixed_period="MONTHLY",
        rate_convention="LINEAR",
        day_count_basis=252,
        calculation_base="MARKET_VALUE",
        accrual_frequency="DAILY",
        billing_frequency="MONTHLY",
        prorate_partial_periods=True,
        created_by=setup.actor,
        created_at=datetime(2026, 12, 11, tzinfo=UTC),
    )
    if payment_account:
        apps.get_model("accounts", "CostPaymentAccount").objects.create(
            policy=setup.policy,
            currency_id="USD",
            account=account,
        )


def policy_costs(setup: Any) -> None:
    ServiceProvider = apps.get_model("providers", "ServiceProvider")
    Entity = apps.get_model("entities", "Entity")
    FeeSchedule = apps.get_model("accounts", "FeeSchedule")
    insurer = ServiceProvider.objects.create(
        entity=setup.policy.insurer_entity,
        roles=["INSURER"],
    )
    manager = ServiceProvider.objects.create(
        entity=Entity.objects.create(entity_kind="COMPANY", display_name="Manager"),
        roles=["ASSET_MANAGER"],
    )
    apps.get_model("accounts", "PolicyProvider").objects.create(
        policy=setup.policy,
        provider=manager,
        role="ASSET_MANAGER",
        created_by=setup.actor,
        created_at=datetime(2026, 12, 1, tzinfo=UTC),
    )
    for version, provider, rate in ((1, insurer, "1"), (1, manager, "2")):
        FeeSchedule.objects.create(
            policy=setup.policy,
            provider=provider,
            version=version,
            effective_from=TODAY,
            currency_id="USD",
            variable_rate_pct=Decimal(rate),
            fixed_period="MONTHLY",
            rate_convention="LINEAR",
            day_count_basis=252,
            calculation_base="NET_ASSETS",
            accrual_frequency="DAILY",
            billing_frequency="MONTHLY",
            prorate_partial_periods=True,
            created_by=setup.actor,
            created_at=datetime(2026, 12, 11, tzinfo=UTC),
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


def test_reprocessing_rebuilds_until_previous_day_and_leaves_target_open() -> None:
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
    assert DailyClosing.objects.count() == 1
    assert list(
        DailyClosing.objects.order_by("closing_date").values_list("net_asset_value", flat=True)
    ) == [Decimal("12000")]
    assert not DailyClosing.objects.filter(id=third.id).exists()
    state = apps.get_model("transactions", "PolicyProcessingState").objects.get(policy=setup.policy)
    assert state.processing_date == TODAY + timedelta(days=3)
    assert state.status == "OPEN"
    assert (
        apps.get_model("products", "PolicyPrice")
        .objects.get(reference_date=TODAY + timedelta(days=3))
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


def test_reprocessing_to_first_day_leaves_it_open_for_ticket_edits() -> None:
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
    assert run.status == "COMPLETED"
    assert run.last_completed_date is None
    assert state.processing_date == TODAY
    assert state.status == "OPEN"
    assert not DailyClosing.objects.exists()
    price = apps.get_model("products", "PolicyPrice").objects.get()
    assert price.reference_date == TODAY
    assert price.unit_price == Decimal("100.000000000000")
    assert price.status == "PRELIMINARY"


def test_reprocessing_open_date_must_be_a_business_day() -> None:
    setup = create_setup()
    open_day(setup)
    contribution(setup)

    with pytest.raises(DomainError) as error:
        execute(
            ProcessDailyRangeCommand(
                actor_id=setup.actor.id,
                policy_id=setup.policy.id,
                start_date=TODAY,
                target_date=TODAY + timedelta(days=2),
                reason="Data final inválida",
            )
        )

    assert error.value.code == "reprocessing_target_not_business_day"


def test_daily_cost_reduces_nav_without_reducing_cash() -> None:
    setup = create_setup()
    open_day(setup)
    contribution(setup)
    account_cost(setup)

    run = execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=TODAY + timedelta(days=3),
        )
    )

    closings = list(DailyClosing.objects.order_by("closing_date"))
    assert run.status == "COMPLETED"
    assert closings[0].net_asset_value == Decimal("10000")
    assert closings[1].net_asset_value == Decimal("9999.603174603175")
    assert closings[1].positions.get(asset=setup.cash_asset).quantity == Decimal("10000")
    accrual = DailyCostAccrual.objects.get()
    assert accrual.calculation_base == Decimal("10000")
    assert accrual.accrued_amount == Decimal("0.396825396825")


def test_month_end_consolidates_daily_accruals_into_one_payable() -> None:
    setup = create_setup()
    open_day(setup)
    contribution(setup)
    account_cost(setup, payment_account=True)

    run = execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=TODAY.replace(day=31),
        )
    )

    payable = CostPayable.objects.get()
    accrued = sum(DailyCostAccrual.objects.values_list("accrued_amount", flat=True), Decimal("0"))
    assert run.status == "COMPLETED"
    assert payable.amount == accrued
    assert payable.payment_account_id == setup.account.id
    assert DailyClosing.objects.latest("closing_date").net_asset_value == Decimal("10000") - accrued


def test_monthly_payable_requires_a_configured_payment_account() -> None:
    setup = create_setup()
    open_day(setup)
    contribution(setup)
    account_cost(setup)

    run = execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=TODAY.replace(day=31),
        )
    )

    assert run.status == "FAILED"
    assert run.error_code == "cost_payment_account_missing"
    assert run.failed_date == TODAY.replace(day=31)
    assert not CostPayable.objects.exists()


def test_all_policy_costs_use_the_same_previous_nav() -> None:
    setup = create_setup()
    open_day(setup)
    contribution(setup)
    policy_costs(setup)

    run = execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=TODAY + timedelta(days=3),
        )
    )

    accruals = list(DailyCostAccrual.objects.order_by("annual_rate_pct"))
    assert run.status == "COMPLETED"
    assert [item.calculation_base for item in accruals] == [Decimal("10000"), Decimal("10000")]
    assert DailyClosing.objects.latest("closing_date").net_asset_value == Decimal(
        "9998.809523809524"
    )


def test_reprocessing_paid_cost_period_is_rejected() -> None:
    setup = create_setup()
    open_day(setup)
    contribution(setup)
    account_cost(setup, payment_account=True)
    execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=TODAY.replace(day=31),
        )
    )
    payable = CostPayable.objects.get()
    payable.paid_amount = payable.amount
    payable.paid_at = datetime(2027, 1, 4, tzinfo=UTC)
    payable.save(update_fields=["paid_amount", "paid_at"])

    run = execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            start_date=TODAY,
            target_date=TODAY,
            reason="Corrigir competência paga",
        )
    )

    assert run.status == "FAILED"
    assert run.error_code == "paid_cost_period_locked"
    assert CostPayable.objects.filter(id=payable.id).exists()


def test_cost_payment_reduces_cash_and_payable_without_second_nav_expense() -> None:
    setup = create_setup()
    open_day(setup)
    contribution(setup)
    account_cost(setup, payment_account=True)
    execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=TODAY.replace(day=31),
        )
    )
    payable = CostPayable.objects.get()
    before = DailyClosing.objects.latest("closing_date")
    payment_date = date(2027, 1, 4)
    schedule_payment(ScheduleCostPaymentCommand(setup.actor.id, payable.id, payment_date))

    run = execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=payment_date,
        )
    )

    payable.refresh_from_db()
    closing = DailyClosing.objects.get(closing_date=payment_date)
    january_cost = DailyCostAccrual.objects.get(reference_date=payment_date).accrued_amount
    assert run.status == "COMPLETED"
    assert payable.paid_amount == payable.amount
    assert payable.paid_at is not None
    assert (
        closing.positions.get(asset=setup.cash_asset).quantity == Decimal("10000") - payable.amount
    )
    assert closing.net_asset_value == before.net_asset_value - january_cost
