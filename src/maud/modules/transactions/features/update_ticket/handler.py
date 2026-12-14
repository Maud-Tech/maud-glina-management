"""Editar diretamente uma boleta cuja data ainda esteja aberta."""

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
from maud.shared.errors import NotFoundError


@dataclass(frozen=True)
class UpdateTicketCommand:
    actor_id: int
    ticket_id: UUID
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
def execute(command: UpdateTicketCommand) -> TicketResponse:
    ticket = TransactionTicket.objects.select_for_update().filter(pk=command.ticket_id).first()
    if ticket is None:
        raise NotFoundError("Boleta não encontrada.", code="ticket_not_found")
    if ticket.policy_id != command.policy_id:
        raise NotFoundError("Boleta não encontrada na apólice.", code="ticket_not_found")
    data = ticket_data(
        transaction_type=command.transaction_type,
        operation_date=command.operation_date,
        quotation_date=command.quotation_date,
        settlement_date=command.settlement_date,
        policy_share_quantity=command.policy_share_quantity,
        legs=command.legs,
    )
    validate_for_policy(command.policy_id, data)
    ticket.transaction_type = command.transaction_type
    ticket.operation_date = command.operation_date
    ticket.quotation_date = command.quotation_date
    ticket.settlement_date = command.settlement_date
    ticket.policy_share_quantity = command.policy_share_quantity
    ticket.observation = command.observation.strip()
    ticket.source_provider = command.source_provider.strip()
    ticket.source_locator = command.source_locator.strip()
    ticket.updated_by_id = command.actor_id
    ticket.save()
    ticket.legs.all().delete()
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
        "transactions.ticket_updated",
        aggregate_type="transaction_ticket",
        aggregate_id=str(ticket.id),
        payload={"ticket_id": str(ticket.id), "policy_id": str(ticket.policy_id)},
    )
    return ticket_response(TransactionTicket.objects.prefetch_related("legs").get(pk=ticket.id))
