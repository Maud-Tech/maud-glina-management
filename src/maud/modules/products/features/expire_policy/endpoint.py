"""POST /api/v1/products/{product_id}/policy/expire: expirar a apólice (ADR 0013).

Expira também o produto ativo ou inativo. Não volta atrás.
"""

from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.products.features.expire_policy.handler import ExpirePolicyCommand, execute
from maud.modules.products.features.expire_policy.schemas import ExpirePolicyRequest
from maud.modules.products.queries import get_product, product_policy
from maud.modules.products.responses import PolicyResponse
from maud.modules.products.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.errors import NotFoundError
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "/{product_id}/policy/expire",
    response={200: PolicyResponse},
    summary="Expirar apólice do produto",
    description=(
        "Com o produto ativo ou inativo, pergunta antes ao app de passivo o que está em aberto "
        "(ADR 0015): `409 product_has_open_items` ou `422 open_items_unavailable`."
    ),
    auth=WRITE_KEY,
)
def post_policy_expiration(
    request: HttpRequest,
    product_id: UUID,
    body: ExpirePolicyRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[PolicyResponse]:
    actor_id = api_actor(request)

    def operation() -> PolicyResponse:
        get_product(product_id)
        policy = product_policy(product_id)
        if policy is None:
            raise NotFoundError("Este produto não tem apólice.", code="policy_not_found")
        return execute(
            ExpirePolicyCommand(actor_id=actor_id, policy_id=policy.id, reason=body.reason)
        )

    result = run_api_write(
        request,
        operation_name="products_post_policy_expiration",
        idempotency_key=idempotency_key,
        payload={"product_id": str(product_id), **body.model_dump(mode="json")},
        response_model=PolicyResponse,
        operation=operation,
        dry_run=dry_run,
    )
    return Status(write_status(dry_run, done=200), result)
