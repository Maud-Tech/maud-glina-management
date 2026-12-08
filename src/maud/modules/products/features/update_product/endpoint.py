"""PATCH /api/v1/products/{product_id}: alterar dados do produto (ADR 0013).

Campo ausente fica como está; `null` em data limpa a data. Código e moeda só no rascunho.
"""

from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.products.features.update_product.handler import UpdateProductCommand, execute
from maud.modules.products.features.update_product.schemas import UpdateProductRequest
from maud.modules.products.queries import get_product
from maud.modules.products.responses import ProductResponse
from maud.modules.products.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.patch(
    "/{product_id}",
    response={200: ProductResponse},
    summary="Alterar produto",
    auth=WRITE_KEY,
)
def patch_product(
    request: HttpRequest,
    product_id: UUID,
    body: UpdateProductRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[ProductResponse]:
    actor_id = api_actor(request)

    def operation() -> ProductResponse:
        product = get_product(product_id)
        current = {
            "code": product.code,
            "name": product.name,
            "description": product.description,
            "base_currency": product.base_currency_id,
            "launch_date": product.launch_date,
            "closing_date": product.closing_date,
        }
        changes = {
            name: value
            for name, value in body.model_dump(exclude_unset=True).items()
            if value is not None or name in ("launch_date", "closing_date")
        }
        return execute(
            UpdateProductCommand(actor_id=actor_id, product_id=product_id, **{**current, **changes})
        )

    result = run_api_write(
        request,
        operation_name="products_patch_product",
        idempotency_key=idempotency_key,
        payload={"product_id": str(product_id), **body.model_dump(mode="json", exclude_unset=True)},
        response_model=ProductResponse,
        operation=operation,
        dry_run=dry_run,
    )
    return Status(write_status(dry_run, done=200), result)
