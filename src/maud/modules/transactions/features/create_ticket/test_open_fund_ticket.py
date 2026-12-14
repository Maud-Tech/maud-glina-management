from datetime import timedelta
from decimal import Decimal

import pytest

from maud.modules.assets.api import asset_views
from maud.modules.transactions.api import ticket_effects_on
from maud.modules.transactions.domain.ticket import LegData, QuantityOrigin
from maud.modules.transactions.features.create_ticket.handler import CreateTicketCommand, execute
from maud.modules.transactions.models import PolicyProcessingState, TransactionTicket
from maud.modules.transactions.tests.factories import TODAY, create_setup
from maud.shared.errors import DomainError
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


def open_processing(setup: object) -> None:
    PolicyProcessingState.objects.create(
        policy=setup.policy,  # type: ignore[attr-defined]
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,  # type: ignore[attr-defined]
    )


def test_asset_view_identifies_open_ended_fund() -> None:
    setup = create_setup()

    views = asset_views({setup.asset.id, setup.open_fund_asset.id})

    assert views[setup.asset.id].is_open_ended_fund is False
    assert views[setup.open_fund_asset.id].is_open_ended_fund is True


def pending_leg(setup: object, *, asset: bool) -> LegData:
    return LegData(
        account_id=setup.account.id,  # type: ignore[attr-defined]
        asset_id=(
            setup.open_fund_asset.id if asset else setup.cash_asset.id  # type: ignore[attr-defined]
        ),
        quantity=None,
        financial_amount=Decimal("1200") if asset else None,
        quantity_origin=QuantityOrigin.CALCULATED,
    )


def test_open_fund_buy_with_financial_amount_accepts_pending_asset_quantity() -> None:
    setup = create_setup()
    open_processing(setup)

    result = execute(
        CreateTicketCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            transaction_type="BUY",
            operation_date=TODAY,
            settlement_date=TODAY + timedelta(days=1),
            quotation_date=TODAY + timedelta(days=2),
            legs=(
                pending_leg(setup, asset=True),
                LegData(setup.account.id, setup.cash_asset.id, Decimal("-1200")),
            ),
        )
    )

    assert result.quotation_date == TODAY + timedelta(days=2)
    assert result.legs[0].quantity is None
    assert result.legs[0].quantity_origin == "CALCULATED"


def test_open_fund_sell_with_units_accepts_pending_cash_amount() -> None:
    setup = create_setup()
    open_processing(setup)

    result = execute(
        CreateTicketCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            transaction_type="SELL",
            operation_date=TODAY,
            quotation_date=TODAY + timedelta(days=1),
            settlement_date=TODAY + timedelta(days=2),
            legs=(
                LegData(setup.account.id, setup.open_fund_asset.id, Decimal("-40")),
                pending_leg(setup, asset=False),
            ),
        )
    )

    assert result.legs[1].quantity is None
    assert result.legs[1].quantity_origin == "CALCULATED"


def test_open_fund_sell_with_financial_amount_accepts_calculated_quantity() -> None:
    setup = create_setup()
    open_processing(setup)

    result = execute(
        CreateTicketCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            transaction_type="SELL",
            operation_date=TODAY,
            quotation_date=TODAY + timedelta(days=1),
            settlement_date=TODAY + timedelta(days=2),
            legs=(
                pending_leg(setup, asset=True),
                LegData(setup.account.id, setup.cash_asset.id, Decimal("1200")),
            ),
        )
    )

    assert result.legs[0].quantity is None


def test_open_fund_ticket_requires_quotation_date() -> None:
    setup = create_setup()
    open_processing(setup)

    with pytest.raises(DomainError) as error:
        execute(
            CreateTicketCommand(
                actor_id=setup.actor.id,
                policy_id=setup.policy.id,
                transaction_type="BUY",
                operation_date=TODAY,
                settlement_date=TODAY,
                legs=(
                    pending_leg(setup, asset=True),
                    LegData(setup.account.id, setup.cash_asset.id, Decimal("-1200")),
                ),
            )
        )

    assert error.value.code == "ticket_quotation_date_required"


@pytest.mark.parametrize(
    ("transaction_type", "quotation_offset", "settlement_offset"),
    [("BUY", 1, 2), ("SELL", 2, 1)],
)
def test_open_fund_ticket_rejects_inconsistent_quotation_and_settlement_dates(
    transaction_type: str, quotation_offset: int, settlement_offset: int
) -> None:
    setup = create_setup()
    open_processing(setup)
    asset_quantity = Decimal("10") if transaction_type == "BUY" else Decimal("-10")
    cash_quantity = Decimal("-120") if transaction_type == "BUY" else Decimal("120")

    with pytest.raises(DomainError) as error:
        execute(
            CreateTicketCommand(
                actor_id=setup.actor.id,
                policy_id=setup.policy.id,
                transaction_type=transaction_type,
                operation_date=TODAY,
                quotation_date=TODAY + timedelta(days=quotation_offset),
                settlement_date=TODAY + timedelta(days=settlement_offset),
                legs=(
                    LegData(setup.account.id, setup.open_fund_asset.id, asset_quantity),
                    LegData(setup.account.id, setup.cash_asset.id, cash_quantity),
                ),
            )
        )

    assert error.value.code == "ticket_fund_dates_invalid"


def test_non_fund_ticket_rejects_quotation_date() -> None:
    setup = create_setup()
    open_processing(setup)

    with pytest.raises(DomainError) as error:
        execute(
            CreateTicketCommand(
                actor_id=setup.actor.id,
                policy_id=setup.policy.id,
                transaction_type="BUY",
                operation_date=TODAY,
                quotation_date=TODAY,
                settlement_date=TODAY,
                legs=(
                    LegData(setup.account.id, setup.asset.id, Decimal("10")),
                    LegData(setup.account.id, setup.cash_asset.id, Decimal("-100")),
                ),
            )
        )

    assert error.value.code == "ticket_quotation_date_not_allowed"


def test_non_fund_leg_requires_quantity() -> None:
    setup = create_setup()
    open_processing(setup)

    with pytest.raises(DomainError) as error:
        execute(
            CreateTicketCommand(
                actor_id=setup.actor.id,
                policy_id=setup.policy.id,
                transaction_type="BUY",
                operation_date=TODAY,
                settlement_date=TODAY,
                legs=(
                    LegData(
                        setup.account.id,
                        setup.asset.id,
                        None,
                        quantity_origin=QuantityOrigin.CALCULATED,
                    ),
                    LegData(setup.account.id, setup.cash_asset.id, Decimal("-100")),
                ),
            )
        )

    assert error.value.code == "ticket_quantity_required"


def test_repeated_open_fund_request_does_not_duplicate_ticket(api: ApiClient) -> None:
    setup = create_setup()
    open_processing(setup)
    body = {
        "policy_id": str(setup.policy.id),
        "transaction_type": "BUY",
        "operation_date": TODAY.isoformat(),
        "settlement_date": (TODAY + timedelta(days=1)).isoformat(),
        "quotation_date": (TODAY + timedelta(days=2)).isoformat(),
        "legs": [
            {
                "account_id": str(setup.account.id),
                "asset_id": str(setup.open_fund_asset.id),
                "quantity": None,
                "financial_amount": "1200",
            },
            {
                "account_id": str(setup.account.id),
                "asset_id": str(setup.cash_asset.id),
                "quantity": "-1200",
            },
        ],
    }

    first = api.post("/transaction-tickets", body, idempotency_key="open-fund-1")
    repeated = api.post("/transaction-tickets", body, idempotency_key="open-fund-1")

    assert first.status_code == 201
    assert repeated.json() == first.json()
    assert TransactionTicket.objects.count() == 1


def test_ticket_effects_are_selected_for_each_exact_lifecycle_date() -> None:
    setup = create_setup()
    open_processing(setup)
    quotation_date = TODAY + timedelta(days=2)
    execute(
        CreateTicketCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            transaction_type="BUY",
            operation_date=TODAY,
            settlement_date=TODAY + timedelta(days=1),
            quotation_date=quotation_date,
            legs=(
                pending_leg(setup, asset=True),
                LegData(setup.account.id, setup.cash_asset.id, Decimal("-1200")),
            ),
        )
    )

    effects = ticket_effects_on(setup.policy.id, quotation_date)

    assert len(effects) == 1
    assert effects[0]["effects"] == ("QUOTATION",)
