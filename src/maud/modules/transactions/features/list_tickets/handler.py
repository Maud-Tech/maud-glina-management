from dataclasses import dataclass
from datetime import date
from uuid import UUID

from maud.modules.transactions.features.schemas import TicketResponse, ticket_response
from maud.modules.transactions.models import TransactionTicket


@dataclass(frozen=True)
class ListTicketsQuery:
    policy_id: UUID | None = None
    account_id: UUID | None = None
    transaction_type: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    asset_ids: frozenset[UUID] = frozenset()
    include_internal: bool = False


def execute(query: ListTicketsQuery) -> list[TicketResponse]:
    tickets = TransactionTicket.objects.prefetch_related("legs").order_by(
        "-operation_date", "-created_at"
    )
    if not query.include_internal:
        tickets = tickets.exclude(transaction_type="COST_PAYMENT")
    if query.policy_id is not None:
        tickets = tickets.filter(policy_id=query.policy_id)
    if query.account_id is not None:
        tickets = tickets.filter(legs__account_id=query.account_id).distinct()
    if query.transaction_type:
        tickets = tickets.filter(transaction_type=query.transaction_type)
    if query.date_from is not None:
        tickets = tickets.filter(operation_date__gte=query.date_from)
    if query.date_to is not None:
        tickets = tickets.filter(operation_date__lte=query.date_to)
    if query.asset_ids:
        tickets = tickets.filter(legs__asset_id__in=query.asset_ids).distinct()
    return [ticket_response(ticket) for ticket in tickets]
