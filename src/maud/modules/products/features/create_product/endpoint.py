"""POST /api/v1/products: cadastrar produto em rascunho (ADR 0013). Mesmo handler da tela.

Sem `launch_date`, o lançamento é a data do envio (relógio do sistema). A tela não muda.
"""

from typing import Annotated

from django.http import HttpRequest, HttpResponse
from ninja import Header, Status

from maud.modules.products.features.create_product.handler import CreateProductCommand, execute
from maud.modules.products.features.create_product.schemas import CreateProductRequest
from maud.modules.products.responses import ProductResponse
from maud.modules.products.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.clock import get_clock
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "",
    response={200: ProductResponse, 201: ProductResponse},
    summary="Cadastrar produto",
    auth=WRITE_KEY,
)
def post_product(
    request: HttpRequest,
    response: HttpResponse,
    body: CreateProductRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[ProductResponse]:
    fields = body.model_dump()
    fields["launch_date"] = body.launch_date or get_clock().now().date()
    command = CreateProductCommand(actor_id=api_actor(request), **fields)
    result = run_api_write(
        request,
        operation_name="products_post_product",
        idempotency_key=idempotency_key,
        payload=body.model_dump(mode="json"),
        response_model=ProductResponse,
        operation=lambda: execute(command),
        dry_run=dry_run,
    )
    if not dry_run:
        response["Location"] = f"/api/v1/products/{result.id}"
    return Status(write_status(dry_run), result)
