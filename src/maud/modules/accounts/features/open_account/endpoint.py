"""POST /api/v1/policies/{policy_id}/accounts: abrir conta da apólice em rascunho (ADR 0013)."""

from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.accounts.features.open_account.handler import OpenAccountCommand, execute
from maud.modules.accounts.features.open_account.schemas import OpenAccountRequest
from maud.modules.accounts.responses import AccountResponse
from maud.modules.accounts.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "/policies/{policy_id}/accounts",
    response={200: AccountResponse, 201: AccountResponse},
    summary="Abrir conta da apólice",
    auth=WRITE_KEY,
)
def post_account(
    request: HttpRequest,
    policy_id: UUID,
    body: OpenAccountRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[AccountResponse]:
    command = OpenAccountCommand(
        actor_id=api_actor(request),
        policy_id=policy_id,
        custodian_id=body.custodian_id,
        broker_id=body.broker_id,
        currency=body.currency,
        terms=body.to_terms(),
    )
    result = run_api_write(
        request,
        operation_name="accounts_post_account",
        idempotency_key=idempotency_key,
        payload={"policy_id": str(policy_id), **body.model_dump(mode="json")},
        response_model=AccountResponse,
        operation=lambda: execute(command),
        dry_run=dry_run,
    )
    return Status(write_status(dry_run), result)
