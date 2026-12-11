from uuid import UUID

from django.http import HttpRequest

from maud.modules.transactions.features.get_ticket.handler import GetTicketQuery, execute
from maud.modules.transactions.features.schemas import TicketResponse
from maud.modules.transactions.router import router


@router.get("/transaction-tickets/{ticket_id}", response=TicketResponse, summary="Ver boleta")
def get_ticket(request: HttpRequest, ticket_id: UUID) -> TicketResponse:
    return execute(GetTicketQuery(ticket_id))
