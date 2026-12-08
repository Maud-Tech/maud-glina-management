"""POST /api/v1/products/{product_id}/policy: cadastrar a apólice do produto (ADR 0013).

Um produto tem uma apólice: por isso a apólice mora debaixo do produto. A leitura continua em
`GET /api/v1/policies/{policy_id}` (`Location`).
"""

from typing import Annotated
from uuid import UUID

from django.http import HttpRequest, HttpResponse
from ninja import Header, Status

from maud.modules.products.features.register_policy.handler import RegisterPolicyCommand, execute
from maud.modules.products.features.register_policy.schemas import RegisterPolicyRequest
from maud.modules.products.responses import PolicyResponse
from maud.modules.products.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "/{product_id}/policy",
    response={200: PolicyResponse, 201: PolicyResponse},
    summary="Cadastrar apólice do produto",
    auth=WRITE_KEY,
)
def post_policy(
    request: HttpRequest,
    response: HttpResponse,
    product_id: UUID,
    body: RegisterPolicyRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[PolicyResponse]:
    command = RegisterPolicyCommand(
        actor_id=api_actor(request), product_id=product_id, **body.model_dump()
    )
    result = run_api_write(
        request,
        operation_name="products_post_policy",
        idempotency_key=idempotency_key,
        payload={"product_id": str(product_id), **body.model_dump(mode="json")},
        response_model=PolicyResponse,
        operation=lambda: execute(command),
        dry_run=dry_run,
    )
    if not dry_run:
        response["Location"] = f"/api/v1/policies/{result.id}"
    return Status(write_status(dry_run), result)
