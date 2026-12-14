"""Registrar uma boleta e suas pernas no dia aberto da apólice."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from django.db import transaction

from maud.modules.transactions.domain.ticket import LegData
from maud.modules.transactions.features.common import ticket_data, validate_for_policy
from maud.modules.transactions.features.schemas import TicketResponse, ticket_response
from maud.modules.transactions.models import TransactionLeg, TransactionTicket
from maud.shared import outbox


@dataclass(frozen=True)
class CreateTicketCommand:
    actor_id: int
    policy_id: UUID
    transaction_type: str
    operation_date: date
    settlement_date: date
    legs: tuple[LegData, ...]
    quotation_date: date | None = None
    policy_share_quantity: Decimal | None = None
    observation: str = ""
    source_provider: str = ""
    source_locator: str = ""


@transaction.atomic
def execute(command: CreateTicketCommand) -> TicketResponse:
    data = ticket_data(
        transaction_type=command.transaction_type,
        operation_date=command.operation_date,
        quotation_date=command.quotation_date,
        settlement_date=command.settlement_date,
        policy_share_quantity=command.policy_share_quantity,
        legs=command.legs,
    )
    validate_for_policy(command.policy_id, data)
    ticket = TransactionTicket.objects.create(
        policy_id=command.policy_id,
        transaction_type=command.transaction_type,
        operation_date=command.operation_date,
        quotation_date=command.quotation_date,
        settlement_date=command.settlement_date,
        policy_share_quantity=command.policy_share_quantity,
        observation=command.observation.strip(),
        source_provider=command.source_provider.strip(),
        source_locator=command.source_locator.strip(),
        created_by_id=command.actor_id,
        updated_by_id=command.actor_id,
    )
    TransactionLeg.objects.bulk_create(
        [
            TransactionLeg(
                ticket=ticket,
                account_id=leg.account_id,
                asset_id=leg.asset_id,
                quantity=leg.quantity,
                quantity_origin=leg.quantity_origin,
                unit_price=leg.unit_price,
                financial_amount=leg.financial_amount,
            )
            for leg in command.legs
        ]
    )
    outbox.publish(
        "transactions.ticket_created",
        aggregate_type="transaction_ticket",
        aggregate_id=str(ticket.id),
        payload={"ticket_id": str(ticket.id), "policy_id": str(ticket.policy_id)},
    )
    return ticket_response(TransactionTicket.objects.prefetch_related("legs").get(pk=ticket.id))
