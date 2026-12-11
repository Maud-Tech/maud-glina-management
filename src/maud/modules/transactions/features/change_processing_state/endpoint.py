from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.transactions.features.change_processing_state.handler import (
    ChangeProcessingStateCommand,
    execute,
)
from maud.modules.transactions.features.schemas import (
    ProcessingStateRequest,
    ProcessingStateResponse,
)
from maud.modules.transactions.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "/policies/{policy_id}/processing-state",
    response={200: ProcessingStateResponse, 201: ProcessingStateResponse},
    summary="Abrir ou fechar processamento",
    auth=WRITE_KEY,
)
def post_processing_state(
    request: HttpRequest,
    policy_id: UUID,
    body: ProcessingStateRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> Status[ProcessingStateResponse]:
    command = ChangeProcessingStateCommand(
        actor_id=api_actor(request),
        policy_id=policy_id,
        processing_date=body.processing_date,
        status=body.status,
    )
    result = run_api_write(
        request,
        operation_name=f"transactions_processing_state:{policy_id}",
        idempotency_key=idempotency_key,
        payload=body.model_dump(mode="json"),
        response_model=ProcessingStateResponse,
        operation=lambda: execute(command),
    )
    return Status(write_status(False), result)
