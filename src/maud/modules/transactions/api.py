"""Fachada pública do módulo transactions."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from django.db import models

from maud.modules.transactions.models import PolicyProcessingState, TransactionTicket


@dataclass(frozen=True)
class ProcessingStateView:
    processing_date: date
    status: str


def processing_state(policy_id: UUID) -> ProcessingStateView | None:
    state = PolicyProcessingState.objects.filter(policy_id=policy_id).first()
    if state is None:
        return None
    return ProcessingStateView(processing_date=state.processing_date, status=state.status)


def ticket_effects_on(policy_id: UUID, on: date) -> tuple[dict[str, object], ...]:
    """Boletas que produzem efeito de operação, cotização ou liquidação em um dia."""
    tickets = (
        TransactionTicket.objects.filter(policy_id=policy_id)
        .filter(
            models.Q(operation_date=on) | models.Q(quotation_date=on) | models.Q(settlement_date=on)
        )
        .prefetch_related("legs")
        .order_by("created_at", "id")
    )
    return tuple(
        {
            "ticket_id": ticket.id,
            "transaction_type": ticket.transaction_type,
            "operation_date": ticket.operation_date,
            "quotation_date": ticket.quotation_date,
            "settlement_date": ticket.settlement_date,
            "effects": tuple(
                effect
                for effect, effect_date in (
                    ("OPERATION", ticket.operation_date),
                    ("QUOTATION", ticket.quotation_date),
                    ("SETTLEMENT", ticket.settlement_date),
                )
                if effect_date == on
            ),
            "legs": tuple(
                {
                    "leg_id": leg.id,
                    "account_id": leg.account_id,
                    "asset_id": leg.asset_id,
                    "quantity": leg.quantity,
                    "quantity_origin": leg.quantity_origin,
                    "unit_price": leg.unit_price,
                    "financial_amount": leg.financial_amount,
                }
                for leg in ticket.legs.all()
            ),
        }
        for ticket in tickets
    )


__all__ = ["ProcessingStateView", "processing_state", "ticket_effects_on"]
