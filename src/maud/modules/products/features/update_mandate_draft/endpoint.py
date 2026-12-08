"""PUT /api/v1/products/{product_id}/mandates/{mandate_id}: termos e limites do rascunho.

Como na tela: manda os termos inteiros e a lista inteira de limites; a slice grava a diferença
(limite ausente da lista é removido). Só rascunho (ADR 0013).
"""

from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.products.features.update_mandate_draft.handler import (
    UpdateMandateDraftCommand,
    execute,
)
from maud.modules.products.features.update_mandate_draft.schemas import UpdateMandateDraftRequest
from maud.modules.products.queries import get_mandate
from maud.modules.products.responses import MandateResponse
from maud.modules.products.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.errors import NotFoundError
from maud.shared.http import WRITE_KEY, api_actor


def check_mandate_of_product(product_id: UUID, mandate_id: UUID) -> None:
    if get_mandate(mandate_id).product_id != product_id:
        raise NotFoundError("Regulamento não encontrado.", code="mandate_not_found")


@router.put(
    "/{product_id}/mandates/{mandate_id}",
    response={200: MandateResponse},
    summary="Gravar termos e limites do rascunho do regulamento",
    auth=WRITE_KEY,
)
def put_mandate_draft(
    request: HttpRequest,
    product_id: UUID,
    mandate_id: UUID,
    body: UpdateMandateDraftRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[MandateResponse]:
    command = UpdateMandateDraftCommand(
        actor_id=api_actor(request),
        mandate_id=mandate_id,
        terms=body.terms.to_terms(),
        limits=tuple(limit.to_terms() for limit in body.limits),
        reason=body.reason,
    )

    def operation() -> MandateResponse:
        check_mandate_of_product(product_id, mandate_id)
        return execute(command)

    result = run_api_write(
        request,
        operation_name="products_put_mandate_draft",
        idempotency_key=idempotency_key,
        payload={"mandate_id": str(mandate_id), **body.model_dump(mode="json")},
        response_model=MandateResponse,
        operation=operation,
        dry_run=dry_run,
    )
    return Status(write_status(dry_run, done=200), result)
