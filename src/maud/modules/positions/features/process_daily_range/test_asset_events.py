from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from unittest.mock import patch

import pytest
from django.apps import apps

from maud.modules.positions.features.list_policy_positions.handler import (
    ListPolicyPositionsQuery,
)
from maud.modules.positions.features.list_policy_positions.handler import (
    execute as list_positions,
)
from maud.modules.positions.features.process_daily_range.handler import (
    ProcessDailyRangeCommand,
    execute,
)
from maud.modules.positions.features.view_policy_statement.handler import PolicyStatementQuery
from maud.modules.positions.features.view_policy_statement.handler import (
    execute as view_statement,
)
from maud.modules.positions.models import (
    AssetEventEffect,
    ClosedAssetEventRight,
    ClosedPosition,
    DailyClosing,
    ProcessingRun,
)
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db

AssetEvent: Any = apps.get_model("assets", "AssetEvent")
AssetPrice: Any = apps.get_model("assets", "AssetPrice")

R = TODAY + timedelta(days=3)
INTERIM = TODAY + timedelta(days=4)
L = TODAY + timedelta(days=5)


def _baseline(*, split_accounts: bool = False, create_price: bool = True) -> Any:
    setup = create_setup()
    run = ProcessingRun.objects.create(
        policy=setup.policy,
        mode=ProcessingRun.Mode.NORMAL,
        start_date=TODAY,
        target_date=TODAY,
        last_completed_date=TODAY,
        status=ProcessingRun.Status.COMPLETED,
        created_by=setup.actor,
    )
    closing = DailyClosing.objects.create(
        policy=setup.policy,
        run=run,
        closing_date=TODAY,
        status="FINAL",
        net_asset_value=Decimal("5000"),
        share_quantity=Decimal("50"),
        unit_price=Decimal("100"),
    )
    quantities = (
        ((setup.account, Decimal("60")), (setup.second_account, Decimal("40")))
        if split_accounts
        else ((setup.account, Decimal("100")),)
    )
    for account, quantity in quantities:
        ClosedPosition.objects.create(
            closing=closing,
            account=account,
            asset=setup.asset,
            position_date=TODAY,
            open_date=TODAY,
            open_price=Decimal("50"),
            adjusted_open_price=Decimal("50"),
            quantity=quantity,
            current_price=Decimal("50"),
            price_type="MKT",
            price_reference_date=TODAY,
        )
    apps.get_model("transactions", "PolicyProcessingState").objects.create(
        policy=setup.policy,
        processing_date=R,
        status="OPEN",
        updated_by=setup.actor,
    )
    if create_price:
        AssetPrice.objects.create(
            asset=setup.asset,
            price_date=R,
            price=Decimal("48"),
            currency_id="USD",
            price_type=AssetPrice.Type.MKT,
        )
    return setup


def _event(
    setup: Any,
    *,
    event_type: str = AssetEvent.Type.DIVIDEND,
    status: str = AssetEvent.Status.SETTLED,
    gross: Decimal | None = Decimal("2"),
    recognition: date = R,
    expected: date | None = L,
    effective: date | None = L,
    currency: str = "USD",
) -> AssetEvent:
    return AssetEvent.objects.create(
        asset=setup.asset,
        event_type=event_type,
        event_date=TODAY,
        recognition_date=recognition,
        expected_settlement_date=expected,
        effective_settlement_date=effective,
        gross_amount_per_unit=gross,
        percentage_rate=Decimal("99"),
        currency_id=currency,
        event_status=status,
    )


def _process(setup: Any, target: date = L) -> ProcessingRun:
    return execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            target_date=target,
        )
    )


@pytest.mark.parametrize(
    "event_type",
    [
        AssetEvent.Type.DIVIDEND,
        AssetEvent.Type.INTEREST,
        AssetEvent.Type.COUPON,
        AssetEvent.Type.INTEREST_ON_EQUITY,
        AssetEvent.Type.PREMIUM,
        AssetEvent.Type.FUND_DISTRIBUTION,
    ],
)
def test_ev01_ev02_recognizes_gross_right_then_settles_cash(event_type: str) -> None:
    setup = _baseline(split_accounts=True)
    event = _event(setup, event_type=event_type)

    run = _process(setup)

    assert run.status == ProcessingRun.Status.COMPLETED
    closings = list(DailyClosing.objects.filter(closing_date__gte=R).order_by("closing_date"))
    assert [(item.net_asset_value, item.unit_price) for item in closings] == [
        (Decimal("5000"), Decimal("100")),
        (Decimal("5000"), Decimal("100")),
        (Decimal("5000"), Decimal("100")),
    ]
    rights = ClosedAssetEventRight.objects.values_list(
        "closing__closing_date", "eligible_quantity", "amount"
    )
    assert sorted(rights) == sorted(
        [
            (R, Decimal("60"), Decimal("120")),
            (R, Decimal("40"), Decimal("80")),
            (INTERIM, Decimal("60"), Decimal("120")),
            (INTERIM, Decimal("40"), Decimal("80")),
        ]
    )
    assert set(
        AssetEventEffect.objects.filter(event=event).values_list("stage", "effect_date")
    ) == {("RECOGNITION", R), ("SETTLEMENT", L)}
    cash = ClosedPosition.objects.filter(closing__closing_date=L, asset=setup.cash_asset)
    assert sum(cash.values_list("quantity", flat=True), Decimal("0")) == Decimal("200")


def test_ev03_uses_only_the_gross_amount_per_unit() -> None:
    setup = _baseline()
    event = _event(setup, gross=Decimal("1.25"))

    run = _process(setup, R)

    assert run.status == ProcessingRun.Status.COMPLETED
    assert ClosedAssetEventRight.objects.get(event=event).amount == Decimal("125")


def test_ev03_percentage_without_gross_amount_blocks_processing() -> None:
    setup = _baseline()
    _event(setup, gross=None)

    run = _process(setup, R)

    assert run.status == ProcessingRun.Status.FAILED
    assert run.error_code == "asset_event_amount_per_unit_missing"
    assert "valor bruto positivo" in run.error_message


def test_ev04_sale_after_record_date_preserves_the_right() -> None:
    setup = _baseline()
    event = _event(setup)
    ticket = apps.get_model("transactions", "TransactionTicket").objects.create(
        policy=setup.policy,
        transaction_type="SELL",
        operation_date=R,
        settlement_date=L,
        created_by=setup.actor,
        updated_by=setup.actor,
    )
    apps.get_model("transactions", "TransactionLeg").objects.create(
        ticket=ticket,
        account=setup.account,
        asset=setup.asset,
        quantity=Decimal("-100"),
        unit_price=Decimal("48"),
    )
    apps.get_model("transactions", "TransactionLeg").objects.create(
        ticket=ticket,
        account=setup.account,
        asset=setup.cash_asset,
        quantity=Decimal("4800"),
    )

    run = _process(setup, R)

    assert run.status == ProcessingRun.Status.COMPLETED
    right = ClosedAssetEventRight.objects.get(event=event)
    assert right.eligible_quantity == Decimal("100")
    assert right.amount == Decimal("200")


def test_ev06_transfer_after_record_date_keeps_original_beneficiary() -> None:
    setup = _baseline()
    event = _event(setup)
    ticket = apps.get_model("transactions", "TransactionTicket").objects.create(
        policy=setup.policy,
        transaction_type="TRANSFER",
        operation_date=R,
        settlement_date=R,
        created_by=setup.actor,
        updated_by=setup.actor,
    )
    for account, quantity in (
        (setup.account, Decimal("-100")),
        (setup.second_account, Decimal("100")),
    ):
        apps.get_model("transactions", "TransactionLeg").objects.create(
            ticket=ticket,
            account=account,
            asset=setup.asset,
            quantity=quantity,
        )

    run = _process(setup, R)

    assert run.status == ProcessingRun.Status.COMPLETED
    right = ClosedAssetEventRight.objects.get(event=event)
    assert right.account_id == setup.account.id


def test_ev05_no_exposure_at_record_date_has_no_effect() -> None:
    setup = _baseline()
    other = apps.get_model("assets", "Asset").objects.create(
        asset_family="EQUITY",
        name="Other",
        short_name="OTHER",
        currency_id="USD",
        market_type="LISTED",
    )
    AssetEvent.objects.create(
        asset=other,
        event_type=AssetEvent.Type.DIVIDEND,
        event_date=TODAY,
        recognition_date=R,
        expected_settlement_date=L,
        effective_settlement_date=L,
        gross_amount_per_unit=Decimal("10"),
        currency_id="USD",
        event_status=AssetEvent.Status.SETTLED,
    )

    run = _process(setup, R)

    assert run.status == ProcessingRun.Status.COMPLETED
    assert not ClosedAssetEventRight.objects.exists()


def test_ev08_expected_event_blocks_at_recognition() -> None:
    setup = _baseline()
    _event(setup, status=AssetEvent.Status.EXPECTED, effective=None)

    run = _process(setup, R)

    assert run.status == ProcessingRun.Status.FAILED
    assert run.error_code == "asset_event_expected_unresolved"


def test_ev09_unsettled_event_is_recognized_and_overdue_is_warned() -> None:
    setup = _baseline()
    event = _event(setup, status=AssetEvent.Status.UNSETTLED, expected=R, effective=None)

    run = _process(setup, INTERIM)

    assert run.status == ProcessingRun.Status.COMPLETED
    assert ClosedAssetEventRight.objects.filter(event=event, closing__closing_date=INTERIM).exists()
    assert "continua em aberto" in DailyClosing.objects.get(closing_date=INTERIM).warnings[0]


@pytest.mark.parametrize(
    ("event_type", "code"),
    [
        (AssetEvent.Type.AMORTIZATION, "asset_event_amortization_unsupported"),
        (AssetEvent.Type.MATURITY, "asset_event_linked_ticket_missing"),
        (AssetEvent.Type.REDEMPTION, "asset_event_linked_ticket_missing"),
        (AssetEvent.Type.STOCK_SPLIT, "asset_event_type_unsupported"),
    ],
)
def test_ev19_ev22_unsupported_confirmed_events_block_safely(event_type: str, code: str) -> None:
    setup = _baseline()
    _event(setup, event_type=event_type)

    run = _process(setup, R)

    assert run.status == ProcessingRun.Status.FAILED
    assert run.error_code == code


def test_ev10_revision_requires_reprocessing_and_replaces_derived_effects() -> None:
    setup = _baseline()
    original = _event(setup, status=AssetEvent.Status.UNSETTLED, effective=None)
    assert _process(setup, R).status == ProcessingRun.Status.COMPLETED
    revision = AssetEvent.objects.create(
        economic_id=original.economic_id,
        version=2,
        supersedes=original,
        asset=setup.asset,
        event_type=original.event_type,
        event_date=TODAY,
        recognition_date=R,
        expected_settlement_date=L,
        gross_amount_per_unit=Decimal("3"),
        currency_id="USD",
        event_status=AssetEvent.Status.UNSETTLED,
        change_reason="Valor corrigido",
    )

    blocked = _process(setup, INTERIM)
    assert blocked.error_code == "asset_event_reprocessing_required"
    rebuilt = execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            start_date=R,
            target_date=INTERIM,
            reason="Revisão do evento",
        )
    )

    assert rebuilt.status == ProcessingRun.Status.COMPLETED
    right = ClosedAssetEventRight.objects.get(closing__closing_date=R)
    assert right.event == revision
    assert right.amount == Decimal("300")
    assert not AssetEventEffect.objects.filter(event=original).exists()


def test_ev15_missing_exact_ex_price_blocks_when_asset_remains() -> None:
    setup = _baseline(create_price=False)
    _event(setup)

    run = _process(setup, R)

    assert run.status == ProcessingRun.Status.FAILED
    assert run.error_code == "asset_event_ex_price_missing"


def test_ev20_currency_incompatible_with_policy_blocks() -> None:
    setup = _baseline()
    apps.get_model("entities", "Currency").objects.create(code="EUR", name="Euro", symbol="€")
    _event(setup, currency="EUR")

    run = _process(setup, R)

    assert run.status == ProcessingRun.Status.FAILED
    assert run.error_code == "asset_event_currency_incompatible"


def test_event_right_and_both_effects_are_available_in_historical_queries() -> None:
    setup = _baseline()
    event = _event(setup)
    assert _process(setup).status == ProcessingRun.Status.COMPLETED

    recognized = list_positions(ListPolicyPositionsQuery(setup.policy.product.code, R))
    settled = list_positions(ListPolicyPositionsQuery(setup.policy.product.code, L))
    statement = view_statement(PolicyStatementQuery(setup.policy.id, R, L))

    assert recognized.totals.receivable_value == Decimal("200")
    assert recognized.obligations[0].event_id == event.id
    assert recognized.obligations[0].source_type == "ASSET_EVENT"
    assert settled.totals.receivable_value == Decimal("0")
    assert [(row.stage, row.financial_amount) for row in statement.rows] == [
        ("RECOGNITION", Decimal("200")),
        ("SETTLEMENT", Decimal("200")),
    ]


def test_ev08_same_day_recognition_and_settlement_are_distinct_and_unique() -> None:
    setup = _baseline()
    event = _event(setup, expected=R, effective=R)

    run = _process(setup, R)

    assert run.status == ProcessingRun.Status.COMPLETED
    assert not ClosedAssetEventRight.objects.filter(event=event).exists()
    assert list(
        AssetEventEffect.objects.filter(event=event)
        .order_by("stage")
        .values_list("stage", "effect_date", "amount")
    ) == [
        ("RECOGNITION", R, Decimal("200")),
        ("SETTLEMENT", R, Decimal("200")),
    ]
    closing = DailyClosing.objects.get(closing_date=R)
    assert closing.net_asset_value == Decimal("5000")
    assert closing.share_quantity == Decimal("50")
    assert closing.unit_price == Decimal("100")
    assert closing.positions.get(asset=setup.cash_asset).quantity == Decimal("200")


def test_ev09_sibling_events_settle_independently() -> None:
    setup = _baseline(create_price=False)
    AssetPrice.objects.create(
        asset=setup.asset,
        price_date=R,
        price=Decimal("47"),
        currency_id="USD",
        price_type=AssetPrice.Type.MKT,
    )
    first = _event(setup, gross=Decimal("2"), expected=INTERIM, effective=INTERIM)
    second = _event(setup, gross=Decimal("1"), expected=L, effective=L)

    run = _process(setup)

    assert run.status == ProcessingRun.Status.COMPLETED
    assert ClosedAssetEventRight.objects.filter(closing__closing_date=R).count() == 2
    assert sum(
        ClosedAssetEventRight.objects.filter(closing__closing_date=R).values_list(
            "amount", flat=True
        ),
        Decimal("0"),
    ) == Decimal("300")
    assert ClosedAssetEventRight.objects.get(closing__closing_date=INTERIM).event == second
    assert ClosedPosition.objects.get(
        closing__closing_date=INTERIM, asset=setup.cash_asset
    ).quantity == Decimal("200")
    assert ClosedPosition.objects.get(
        closing__closing_date=L, asset=setup.cash_asset
    ).quantity == Decimal("300")
    assert AssetEventEffect.objects.filter(event=first, stage="SETTLEMENT").count() == 1
    assert AssetEventEffect.objects.filter(event=second, stage="SETTLEMENT").count() == 1


def test_ev11_late_confirmation_credits_only_on_the_effective_date() -> None:
    setup = _baseline()
    event = _event(setup, status=AssetEvent.Status.UNSETTLED, expected=R, effective=None)
    assert _process(setup, R).status == ProcessingRun.Status.COMPLETED
    event.event_status = AssetEvent.Status.SETTLED
    event.effective_settlement_date = INTERIM
    event.save(update_fields=["event_status", "effective_settlement_date"])

    confirmed = _process(setup, INTERIM)

    assert confirmed.status == ProcessingRun.Status.COMPLETED
    assert not ClosedAssetEventRight.objects.filter(closing__closing_date=INTERIM).exists()
    assert ClosedPosition.objects.get(
        closing__closing_date=INTERIM, asset=setup.cash_asset
    ).quantity == Decimal("200")
    assert AssetEventEffect.objects.filter(event=event, stage="SETTLEMENT").count() == 1


def test_ev13_cancellation_removes_derived_right_after_reprocessing() -> None:
    setup = _baseline(create_price=False)
    AssetPrice.objects.create(
        asset=setup.asset,
        price_date=R,
        price=Decimal("50"),
        currency_id="USD",
        price_type=AssetPrice.Type.MKT,
    )
    event = _event(setup, status=AssetEvent.Status.UNSETTLED, effective=None)
    assert _process(setup, R).status == ProcessingRun.Status.COMPLETED
    event.event_status = AssetEvent.Status.CANCELED
    event.canceled_at = (
        apps.get_model("assets", "AssetEvent")._meta.get_field("known_at").get_default()
    )
    event.cancellation_reason = "Evento cancelado na origem"
    event.save(update_fields=["event_status", "canceled_at", "cancellation_reason"])

    rebuilt = execute(
        ProcessDailyRangeCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            start_date=R,
            target_date=INTERIM,
            reason="Cancelamento confirmado",
        )
    )

    assert rebuilt.status == ProcessingRun.Status.COMPLETED
    assert not ClosedAssetEventRight.objects.exists()
    assert not AssetEventEffect.objects.exists()
    assert DailyClosing.objects.get(closing_date=R).net_asset_value == Decimal("5000")


def test_ev14_reprocessing_twice_reconstructs_the_same_economic_series() -> None:
    setup = _baseline()
    _event(setup)
    assert _process(setup).status == ProcessingRun.Status.COMPLETED

    def series() -> list[tuple[date, Decimal, Decimal, Decimal]]:
        return list(
            DailyClosing.objects.filter(closing_date__gte=R)
            .order_by("closing_date")
            .values_list("closing_date", "net_asset_value", "share_quantity", "unit_price")
        )

    original = series()
    target = L + timedelta(days=1)
    for attempt in range(2):
        run = execute(
            ProcessDailyRangeCommand(
                actor_id=setup.actor.id,
                policy_id=setup.policy.id,
                start_date=R,
                target_date=target,
                reason=f"Reconstrução {attempt + 1}",
            )
        )
        assert run.status == ProcessingRun.Status.COMPLETED
        assert series() == original
        assert AssetEventEffect.objects.count() == 2
        assert ClosedPosition.objects.get(
            closing__closing_date=L, asset=setup.cash_asset
        ).quantity == Decimal("200")


def test_ev18_settlement_failure_rolls_back_the_whole_day_and_retry_is_unique() -> None:
    setup = _baseline()
    event = _event(setup)
    assert _process(setup, INTERIM).status == ProcessingRun.Status.COMPLETED
    previous_right = ClosedAssetEventRight.objects.get(closing__closing_date=INTERIM)

    with patch.object(AssetEventEffect.objects, "create", side_effect=RuntimeError("falha")):
        failed = _process(setup, L)

    assert failed.status == ProcessingRun.Status.FAILED
    assert not DailyClosing.objects.filter(closing_date=L).exists()
    assert ClosedAssetEventRight.objects.filter(id=previous_right.id).exists()
    assert (
        apps.get_model("transactions", "PolicyProcessingState")
        .objects.get(policy=setup.policy)
        .processing_date
        == L
    )

    retried = _process(setup, L)
    assert retried.status == ProcessingRun.Status.COMPLETED
    assert AssetEventEffect.objects.filter(event=event, stage="SETTLEMENT").count() == 1
    assert ClosedPosition.objects.get(
        closing__closing_date=L, asset=setup.cash_asset
    ).quantity == Decimal("200")
