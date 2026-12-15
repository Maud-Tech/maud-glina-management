"""Cria uma boleta interna, de uma perna de caixa, para pagar custo."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from django.db import transaction

from maud.modules.transactions.features.schemas import TicketResponse, ticket_response
from maud.modules.transactions.models import TransactionLeg, TransactionTicket
from maud.shared import outbox

COST_PAYMENT = "COST_PAYMENT"
SOURCE = "management.cost_payable"


@dataclass(frozen=True)
class CreateCostPaymentTicketCommand:
    actor_id: int
    policy_id: UUID
    account_id: UUID
    cash_asset_id: UUID
    settlement_date: date
    amount: Decimal
    payable_id: UUID
    observation: str


@transaction.atomic
def execute(command: CreateCostPaymentTicketCommand) -> TicketResponse:
    existing = TransactionTicket.objects.filter(
        source_provider=SOURCE,
        source_locator=str(command.payable_id),
    ).first()
    if existing is not None:
        return ticket_response(existing)
    ticket = TransactionTicket.objects.create(
        policy_id=command.policy_id,
        transaction_type=COST_PAYMENT,
        operation_date=command.settlement_date,
        settlement_date=command.settlement_date,
        observation=command.observation.strip(),
        source_provider=SOURCE,
        source_locator=str(command.payable_id),
        created_by_id=command.actor_id,
        updated_by_id=command.actor_id,
    )
    TransactionLeg.objects.create(
        ticket=ticket,
        account_id=command.account_id,
        asset_id=command.cash_asset_id,
        quantity=-command.amount,
        financial_amount=command.amount,
    )
    outbox.publish(
        "transactions.cost_payment_ticket_created",
        aggregate_type="transaction_ticket",
        aggregate_id=str(ticket.id),
        payload={
            "ticket_id": str(ticket.id),
            "policy_id": str(ticket.policy_id),
            "payable_id": str(command.payable_id),
        },
    )
    return ticket_response(TransactionTicket.objects.prefetch_related("legs").get(pk=ticket.id))
