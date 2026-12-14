"""POST /api/v1/products/{product_id}/status: ativar, inativar ou encerrar (ADR 0013)."""

from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.products.features.change_product_status.handler import (
    ChangeProductStatusCommand,
    execute,
)
from maud.modules.products.features.change_product_status.schemas import (
    ChangeProductStatusRequest,
)
from maud.modules.products.responses import ProductResponse
from maud.modules.products.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "/{product_id}/status",
    response={200: ProductResponse},
    summary="Mudar status do produto",
    description=(
        "Inativar ou encerrar pergunta ao app de passivo o que está em aberto (ADR 0015). Com "
        "operação aguardando liquidação, cliente com posição ou estoque da Glina: "
        "`409 product_has_open_items`, citando tudo na `message` e em `open_items`. Passivo sem "
        "resposta: `422 open_items_unavailable`."
    ),
    auth=WRITE_KEY,
)
def post_product_status(
    request: HttpRequest,
    product_id: UUID,
    body: ChangeProductStatusRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[ProductResponse]:
    command = ChangeProductStatusCommand(
        actor_id=api_actor(request), product_id=product_id, **body.model_dump()
    )
    result = run_api_write(
        request,
        operation_name="products_post_product_status",
        idempotency_key=idempotency_key,
        payload={"product_id": str(product_id), **body.model_dump(mode="json")},
        response_model=ProductResponse,
        operation=lambda: execute(command),
        dry_run=dry_run,
    )
    return Status(write_status(dry_run, done=200), result)
