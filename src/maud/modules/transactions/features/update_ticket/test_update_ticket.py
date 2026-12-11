from decimal import Decimal

import pytest

from maud.modules.transactions.domain.ticket import LegData
from maud.modules.transactions.features.create_ticket.handler import CreateTicketCommand
from maud.modules.transactions.features.create_ticket.handler import execute as create_ticket
from maud.modules.transactions.features.update_ticket.handler import UpdateTicketCommand
from maud.modules.transactions.features.update_ticket.handler import execute as update_ticket
from maud.modules.transactions.models import PolicyProcessingState
from maud.modules.transactions.tests.factories import TODAY, create_setup
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db


def contribution(setup: object) -> object:
    return create_ticket(
        CreateTicketCommand(
            actor_id=setup.actor.id,  # type: ignore[attr-defined]
            policy_id=setup.policy.id,  # type: ignore[attr-defined]
            transaction_type="CONTRIBUTION",
            operation_date=TODAY,
            settlement_date=TODAY,
            policy_share_quantity=Decimal("1000"),
            legs=(
                LegData(
                    setup.account.id,  # type: ignore[attr-defined]
                    setup.cash_asset.id,  # type: ignore[attr-defined]
                    Decimal("10000"),
                ),
            ),
        )
    )


def test_ticket_on_open_processing_date_can_be_updated() -> None:
    setup = create_setup()
    PolicyProcessingState.objects.create(
        policy=setup.policy, processing_date=TODAY, status="OPEN", updated_by=setup.actor
    )
    ticket = contribution(setup)

    result = update_ticket(
        UpdateTicketCommand(
            actor_id=setup.actor.id,
            ticket_id=ticket.id,  # type: ignore[attr-defined]
            policy_id=setup.policy.id,
            transaction_type="CONTRIBUTION",
            operation_date=TODAY,
            settlement_date=TODAY,
            policy_share_quantity=Decimal("1200"),
            legs=(LegData(setup.account.id, setup.cash_asset.id, Decimal("12000")),),
        )
    )

    assert result.policy_share_quantity == Decimal("1200")
    assert result.legs[0].quantity == Decimal("12000")


def test_ticket_on_closed_processing_date_is_rejected() -> None:
    setup = create_setup()
    state = PolicyProcessingState.objects.create(
        policy=setup.policy, processing_date=TODAY, status="OPEN", updated_by=setup.actor
    )
    ticket = contribution(setup)
    state.status = "CLOSED"
    state.save(update_fields=["status"])

    with pytest.raises(DomainError) as error:
        update_ticket(
            UpdateTicketCommand(
                actor_id=setup.actor.id,
                ticket_id=ticket.id,  # type: ignore[attr-defined]
                policy_id=setup.policy.id,
                transaction_type="CONTRIBUTION",
                operation_date=TODAY,
                settlement_date=TODAY,
                policy_share_quantity=Decimal("1200"),
                legs=(LegData(setup.account.id, setup.cash_asset.id, Decimal("12000")),),
            )
        )

    assert error.value.code == "processing_not_open"
