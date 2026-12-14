from datetime import date
from uuid import UUID

from django.http import HttpRequest

from maud.modules.transactions.features.list_tickets.handler import ListTicketsQuery, execute
from maud.modules.transactions.features.schemas import TicketResponse
from maud.modules.transactions.router import router


@router.get("/transaction-tickets", response=list[TicketResponse], summary="Listar boletas")
def get_tickets(
    request: HttpRequest,
    policy_id: UUID | None = None,
    transaction_type: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[TicketResponse]:
    return execute(
        ListTicketsQuery(
            policy_id=policy_id,
            transaction_type=transaction_type,
            date_from=date_from,
            date_to=date_to,
        )
    )
