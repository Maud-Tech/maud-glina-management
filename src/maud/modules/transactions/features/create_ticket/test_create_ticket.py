from decimal import Decimal
from uuid import uuid4

import pytest

from maud.modules.transactions.domain.ticket import LegData
from maud.modules.transactions.features.create_ticket.handler import CreateTicketCommand, execute
from maud.modules.transactions.models import PolicyProcessingState, TransactionTicket
from maud.modules.transactions.tests.factories import TODAY, create_setup
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


def open_processing(setup: object) -> None:
    PolicyProcessingState.objects.create(
        policy=setup.policy,  # type: ignore[attr-defined]
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,  # type: ignore[attr-defined]
    )


def test_buy_ticket_is_created_for_policy_account() -> None:
    setup = create_setup()
    open_processing(setup)

    result = execute(
        CreateTicketCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            transaction_type="BUY",
            operation_date=TODAY,
            settlement_date=TODAY,
            legs=(
                LegData(setup.account.id, setup.asset.id, Decimal("100"), Decimal("10")),
                LegData(setup.account.id, setup.cash_asset.id, Decimal("-1000")),
            ),
        )
    )

    assert result.transaction_type == "BUY"
    assert [leg.quantity for leg in result.legs] == [Decimal("100"), Decimal("-1000")]


@pytest.mark.parametrize(
    ("transaction_type", "cash_quantity"),
    [("CONTRIBUTION", Decimal("10000")), ("REDEMPTION", Decimal("-10000"))],
)
def test_capital_ticket_records_cash_and_issued_shares(
    transaction_type: str, cash_quantity: Decimal
) -> None:
    setup = create_setup()
    open_processing(setup)

    result = execute(
        CreateTicketCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            transaction_type=transaction_type,
            operation_date=TODAY,
            settlement_date=TODAY,
            policy_share_quantity=Decimal("1000"),
            legs=(LegData(setup.account.id, setup.cash_asset.id, cash_quantity),),
        )
    )

    assert result.policy_share_quantity == Decimal("1000")
    assert result.legs[0].quantity == cash_quantity


def test_account_from_another_policy_is_rejected() -> None:
    setup = create_setup()
    open_processing(setup)
    with pytest.raises(Exception) as error:
        execute(
            CreateTicketCommand(
                actor_id=setup.actor.id,
                policy_id=setup.policy.id,
                transaction_type="CONTRIBUTION",
                operation_date=TODAY,
                settlement_date=TODAY,
                policy_share_quantity=Decimal("1000"),
                legs=(LegData(uuid4(), setup.cash_asset.id, Decimal("10000")),),
            )
        )

    assert getattr(error.value, "code", None) == "ticket_account_wrong_policy"


def test_repeated_create_request_does_not_duplicate_ticket(api: ApiClient) -> None:
    setup = create_setup()
    open_processing(setup)
    body = {
        "policy_id": str(setup.policy.id),
        "transaction_type": "CONTRIBUTION",
        "operation_date": TODAY.isoformat(),
        "settlement_date": TODAY.isoformat(),
        "policy_share_quantity": "1000",
        "legs": [
            {
                "account_id": str(setup.account.id),
                "asset_id": str(setup.cash_asset.id),
                "quantity": "10000",
            }
        ],
    }

    first = api.post("/transaction-tickets", body, idempotency_key="ticket-1")
    repeated = api.post("/transaction-tickets", body, idempotency_key="ticket-1")

    assert first.status_code == 201
    assert repeated.json() == first.json()
    assert TransactionTicket.objects.count() == 1
