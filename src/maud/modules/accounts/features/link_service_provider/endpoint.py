"""POST /api/v1/service-links: vincular prestador à apólice (ADR 0013, ADR 0014)."""

from typing import Annotated

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.accounts.features.link_service_provider.handler import (
    LinkServiceProviderCommand,
    execute,
)
from maud.modules.accounts.features.link_service_provider.schemas import (
    LinkServiceProviderRequest,
    ServiceLinkResponse,
)
from maud.modules.accounts.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "/service-links",
    response={200: ServiceLinkResponse, 201: ServiceLinkResponse},
    summary="Vincular prestador",
    auth=WRITE_KEY,
)
def post_service_link(
    request: HttpRequest,
    body: LinkServiceProviderRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[ServiceLinkResponse]:
    command = LinkServiceProviderCommand(actor_id=api_actor(request), **body.model_dump())

    def operation() -> ServiceLinkResponse:
        link = execute(command)
        return ServiceLinkResponse(id=link.id, provider_name=link.provider_name)

    result = run_api_write(
        request,
        operation_name="accounts_post_service_link",
        idempotency_key=idempotency_key,
        payload=body.model_dump(mode="json"),
        response_model=ServiceLinkResponse,
        operation=operation,
        dry_run=dry_run,
    )
    return Status(write_status(dry_run), result)
