from typing import Annotated

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.transactions.features.receive_capital_movement.handler import (
    ReceiveCapitalMovementCommand,
    execute,
)
from maud.modules.transactions.features.receive_capital_movement.schemas import (
    CapitalMovementRequest,
    CapitalMovementResponse,
)
from maud.modules.transactions.router import router
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "/capital-movements/settled",
    response={
        200: CapitalMovementResponse,
        201: CapitalMovementResponse,
        202: CapitalMovementResponse,
    },
    summary="Receber aporte ou resgate liquidado",
    auth=WRITE_KEY,
)
def post_settled_capital_movement(
    request: HttpRequest,
    body: CapitalMovementRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> Status[CapitalMovementResponse]:
    # A inbox, identificada por operation_id, é a idempotência deste fluxo. Não usamos o cache
    # genérico aqui porque uma resposta PENDING precisa ser reavaliada nas tentativas seguintes.
    result = execute(
        ReceiveCapitalMovementCommand(actor_id=api_actor(request), **body.model_dump())
    )
    if result.status == "PENDING":
        return Status(202, result)
    return Status(201 if result.ticket_id else 200, result)
