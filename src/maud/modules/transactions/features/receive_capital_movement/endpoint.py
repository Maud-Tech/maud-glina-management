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
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "/capital-movements/settled",
    response={200: CapitalMovementResponse, 201: CapitalMovementResponse},
    summary="Receber aporte ou resgate liquidado",
    auth=WRITE_KEY,
)
def post_settled_capital_movement(
    request: HttpRequest,
    body: CapitalMovementRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> Status[CapitalMovementResponse]:
    result = run_api_write(
        request,
        operation_name="transactions_post_settled_capital_movement",
        idempotency_key=idempotency_key,
        payload=body.model_dump(mode="json"),
        response_model=CapitalMovementResponse,
        operation=lambda: execute(
            ReceiveCapitalMovementCommand(actor_id=api_actor(request), **body.model_dump())
        ),
    )
    return Status(write_status(False), result)
