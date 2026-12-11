from dataclasses import dataclass
from uuid import UUID

from maud.modules.transactions.features.schemas import TicketResponse, ticket_response
from maud.modules.transactions.models import TransactionTicket
from maud.shared.errors import NotFoundError


@dataclass(frozen=True)
class GetTicketQuery:
    ticket_id: UUID


def execute(query: GetTicketQuery) -> TicketResponse:
    ticket = TransactionTicket.objects.prefetch_related("legs").filter(pk=query.ticket_id).first()
    if ticket is None:
        raise NotFoundError("Boleta não encontrada.", code="ticket_not_found")
    return ticket_response(ticket)
