"""POST /api/v1/service-links/{link_id}/unlink: desvincular com data de saída (ADR 0013)."""

from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.accounts.features.unlink_service_provider.handler import (
    UnlinkServiceProviderCommand,
    execute,
)
from maud.modules.accounts.features.unlink_service_provider.schemas import (
    ServiceLinkEndedResponse,
    UnlinkServiceProviderRequest,
)
from maud.modules.accounts.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "/service-links/{link_id}/unlink",
    response={200: ServiceLinkEndedResponse},
    summary="Desvincular prestador",
    auth=WRITE_KEY,
)
def post_service_unlink(
    request: HttpRequest,
    link_id: UUID,
    body: UnlinkServiceProviderRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[ServiceLinkEndedResponse]:
    command = UnlinkServiceProviderCommand(
        actor_id=api_actor(request), link_id=link_id, **body.model_dump()
    )

    def operation() -> ServiceLinkEndedResponse:
        return ServiceLinkEndedResponse(id=execute(command), exit_date=body.exit_date)

    result = run_api_write(
        request,
        operation_name="accounts_post_service_unlink",
        idempotency_key=idempotency_key,
        payload={"link_id": str(link_id), **body.model_dump(mode="json")},
        response_model=ServiceLinkEndedResponse,
        operation=operation,
        dry_run=dry_run,
    )
    return Status(write_status(dry_run, done=200), result)
