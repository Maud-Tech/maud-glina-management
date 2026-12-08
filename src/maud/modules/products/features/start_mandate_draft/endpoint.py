"""POST /api/v1/products/{product_id}/mandates: abrir o rascunho da próxima versão (ADR 0013).

Copia a última versão publicada (ou nasce vazio na primeira). Um rascunho por vez.
"""

from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.products.features.start_mandate_draft.handler import (
    StartMandateDraftCommand,
    execute,
)
from maud.modules.products.responses import MandateResponse
from maud.modules.products.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "/{product_id}/mandates",
    response={200: MandateResponse, 201: MandateResponse},
    summary="Abrir rascunho do regulamento",
    auth=WRITE_KEY,
)
def post_mandate_draft(
    request: HttpRequest,
    product_id: UUID,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[MandateResponse]:
    command = StartMandateDraftCommand(actor_id=api_actor(request), product_id=product_id)
    result = run_api_write(
        request,
        operation_name="products_post_mandate_draft",
        idempotency_key=idempotency_key,
        payload={"product_id": str(product_id)},
        response_model=MandateResponse,
        operation=lambda: execute(command),
        dry_run=dry_run,
    )
    return Status(write_status(dry_run), result)
