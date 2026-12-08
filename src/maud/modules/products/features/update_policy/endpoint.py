"""PATCH /api/v1/products/{product_id}/policy: alterar número, seguradora e vigência (ADR 0013).

Campo ausente fica como está; `null` em data limpa a data. Estender a vigência de apólice vencida
volta a aceitar operações.
"""

from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.products.features.update_policy.handler import UpdatePolicyCommand, execute
from maud.modules.products.features.update_policy.schemas import UpdatePolicyRequest
from maud.modules.products.queries import get_product, product_policy
from maud.modules.products.responses import PolicyResponse
from maud.modules.products.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.errors import NotFoundError
from maud.shared.http import WRITE_KEY, api_actor


@router.patch(
    "/{product_id}/policy",
    response={200: PolicyResponse},
    summary="Alterar apólice do produto",
    auth=WRITE_KEY,
)
def patch_policy(
    request: HttpRequest,
    product_id: UUID,
    body: UpdatePolicyRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[PolicyResponse]:
    actor_id = api_actor(request)

    def operation() -> PolicyResponse:
        get_product(product_id)
        policy = product_policy(product_id)
        if policy is None:
            raise NotFoundError("Este produto não tem apólice.", code="policy_not_found")
        current = {
            "policy_number": policy.policy_number,
            "insurer_entity_id": policy.insurer_entity_id,
            "effective_from": policy.effective_from,
            "effective_until": policy.effective_until,
            "issue_date": policy.issue_date,
        }
        changes = {
            name: value
            for name, value in body.model_dump(exclude_unset=True).items()
            if value is not None or name in ("effective_until", "issue_date")
        }
        return execute(
            UpdatePolicyCommand(actor_id=actor_id, policy_id=policy.id, **{**current, **changes})
        )

    result = run_api_write(
        request,
        operation_name="products_patch_policy",
        idempotency_key=idempotency_key,
        payload={"product_id": str(product_id), **body.model_dump(mode="json", exclude_unset=True)},
        response_model=PolicyResponse,
        operation=operation,
        dry_run=dry_run,
    )
    return Status(write_status(dry_run, done=200), result)
