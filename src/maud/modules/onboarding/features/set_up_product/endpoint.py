"""POST /api/v1/product-setups: produto completo numa chamada só (ADR 0013).

Uma transação: ou tudo entra, ou nada. Alterar depois é pelas rotas de cada recurso
(`/products/...`, `/accounts/...`, `/fee-schedules`).
"""

from typing import Annotated

from django.http import HttpRequest, HttpResponse
from ninja import Header, Status

from maud.modules.onboarding.features.set_up_product.handler import SetUpProductCommand, execute
from maud.modules.onboarding.features.set_up_product.schemas import (
    SetUpProductRequest,
    SetUpProductResponse,
)
from maud.modules.onboarding.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "",
    response={200: SetUpProductResponse, 201: SetUpProductResponse},
    summary="Criar produto completo (produto, apólice, regulamento, contas e custos)",
    auth=WRITE_KEY,
)
def post_product_setup(
    request: HttpRequest,
    response: HttpResponse,
    body: SetUpProductRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[SetUpProductResponse]:
    command = SetUpProductCommand(actor_id=api_actor(request), request=body)
    result = run_api_write(
        request,
        operation_name="onboarding_post_product_setup",
        idempotency_key=idempotency_key,
        payload=body.model_dump(mode="json"),
        response_model=SetUpProductResponse,
        operation=lambda: execute(command),
        dry_run=dry_run,
    )
    if not dry_run:
        response["Location"] = f"/api/v1/products/{result.product.id}"
    return Status(write_status(dry_run), result)
