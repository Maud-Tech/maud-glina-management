"""Fachada pública do módulo transactions."""

from datetime import date
from uuid import UUID

from maud.modules.transactions.models import TransactionLeg


def posted_legs_through(policy_id: UUID, through: date) -> tuple[dict[str, object], ...]:
    """Pernas que o futuro processamento de posições poderá consumir."""
    legs = TransactionLeg.objects.filter(
        ticket__policy_id=policy_id, ticket__settlement_date__lte=through
    ).order_by("ticket__settlement_date", "ticket__created_at", "id")
    return tuple(
        {
            "ticket_id": leg.ticket_id,
            "account_id": leg.account_id,
            "asset_id": leg.asset_id,
            "quantity": leg.quantity,
            "settlement_date": leg.ticket.settlement_date,
        }
        for leg in legs.select_related("ticket")
    )


__all__ = ["posted_legs_through"]
