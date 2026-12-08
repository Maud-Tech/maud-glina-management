"""POST /api/v1/products/{product_id}/mandates/{mandate_id}/publish: publicar o rascunho.

Versão publicada nunca muda e vale para todos a partir de `effective_from` (ADR 0013).
"""

from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.products.features.publish_mandate.handler import PublishMandateCommand, execute
from maud.modules.products.features.publish_mandate.schemas import PublishMandateRequest
from maud.modules.products.features.update_mandate_draft.endpoint import check_mandate_of_product
from maud.modules.products.responses import MandateResponse
from maud.modules.products.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "/{product_id}/mandates/{mandate_id}/publish",
    response={200: MandateResponse},
    summary="Publicar regulamento",
    auth=WRITE_KEY,
)
def post_mandate_publication(
    request: HttpRequest,
    product_id: UUID,
    mandate_id: UUID,
    body: PublishMandateRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[MandateResponse]:
    command = PublishMandateCommand(
        actor_id=api_actor(request), mandate_id=mandate_id, **body.model_dump()
    )

    def operation() -> MandateResponse:
        check_mandate_of_product(product_id, mandate_id)
        return execute(command)

    result = run_api_write(
        request,
        operation_name="products_post_mandate_publication",
        idempotency_key=idempotency_key,
        payload={"mandate_id": str(mandate_id), **body.model_dump(mode="json")},
        response_model=MandateResponse,
        operation=operation,
        dry_run=dry_run,
    )
    return Status(write_status(dry_run, done=200), result)
