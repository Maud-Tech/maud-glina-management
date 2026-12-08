"""POST /api/v1/service-links/{link_id}/replace: trocar o prestador do papel (ADR 0014)."""

from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.accounts.features.link_service_provider.schemas import ServiceLinkResponse
from maud.modules.accounts.features.replace_service_provider.handler import (
    ReplaceServiceProviderCommand,
    execute,
)
from maud.modules.accounts.features.replace_service_provider.schemas import (
    ReplaceServiceProviderRequest,
)
from maud.modules.accounts.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "/service-links/{link_id}/replace",
    response={200: ServiceLinkResponse, 201: ServiceLinkResponse},
    summary="Trocar o prestador do papel",
    auth=WRITE_KEY,
)
def post_service_link_replacement(
    request: HttpRequest,
    link_id: UUID,
    body: ReplaceServiceProviderRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[ServiceLinkResponse]:
    command = ReplaceServiceProviderCommand(
        actor_id=api_actor(request), link_id=link_id, **body.model_dump()
    )

    def operation() -> ServiceLinkResponse:
        link = execute(command)
        return ServiceLinkResponse(id=link.id, provider_name=link.provider_name)

    result = run_api_write(
        request,
        operation_name="accounts_post_service_link_replacement",
        idempotency_key=idempotency_key,
        payload={"link_id": str(link_id), **body.model_dump(mode="json")},
        response_model=ServiceLinkResponse,
        operation=operation,
        dry_run=dry_run,
    )
    return Status(write_status(dry_run), result)
