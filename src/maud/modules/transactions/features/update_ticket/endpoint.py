from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.transactions.domain.ticket import LegData, QuantityOrigin
from maud.modules.transactions.features.schemas import TicketRequest, TicketResponse
from maud.modules.transactions.features.update_ticket.handler import UpdateTicketCommand, execute
from maud.modules.transactions.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.patch(
    "/transaction-tickets/{ticket_id}",
    response=TicketResponse,
    summary="Editar boleta",
    auth=WRITE_KEY,
)
def patch_ticket(
    request: HttpRequest,
    ticket_id: UUID,
    body: TicketRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[TicketResponse]:
    command = UpdateTicketCommand(
        actor_id=api_actor(request),
        ticket_id=ticket_id,
        policy_id=body.policy_id,
        transaction_type=body.transaction_type,
        operation_date=body.operation_date,
        quotation_date=body.quotation_date,
        settlement_date=body.settlement_date,
        policy_share_quantity=body.policy_share_quantity,
        legs=tuple(
            LegData(
                **leg.model_dump(),
                quantity_origin=(
                    QuantityOrigin.CALCULATED if leg.quantity is None else QuantityOrigin.INFORMED
                ),
            )
            for leg in body.legs
        ),
        observation=body.observation,
        source_provider=body.source_provider,
        source_locator=body.source_locator,
    )
    result = run_api_write(
        request,
        operation_name=f"transactions_patch_ticket:{ticket_id}",
        idempotency_key=idempotency_key,
        payload=body.model_dump(mode="json"),
        response_model=TicketResponse,
        operation=lambda: execute(command),
        dry_run=dry_run,
    )
    return Status(write_status(dry_run, done=200), result)
