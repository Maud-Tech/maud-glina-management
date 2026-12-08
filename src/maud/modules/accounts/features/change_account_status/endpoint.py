"""POST /api/v1/accounts/{account_id}/status: ativar, inativar ou encerrar a conta (ADR 0013).

Ativar exige apólice ativa e custo do custodiante em vigor (regra da slice).
"""

from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.accounts.features.change_account_status.handler import (
    ChangeAccountStatusCommand,
    execute,
)
from maud.modules.accounts.features.change_account_status.schemas import (
    ChangeAccountStatusRequest,
)
from maud.modules.accounts.responses import AccountResponse
from maud.modules.accounts.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "/accounts/{account_id}/status",
    response={200: AccountResponse},
    summary="Mudar status da conta",
    auth=WRITE_KEY,
)
def post_account_status(
    request: HttpRequest,
    account_id: UUID,
    body: ChangeAccountStatusRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[AccountResponse]:
    command = ChangeAccountStatusCommand(
        actor_id=api_actor(request), account_id=account_id, **body.model_dump()
    )
    result = run_api_write(
        request,
        operation_name="accounts_post_account_status",
        idempotency_key=idempotency_key,
        payload={"account_id": str(account_id), **body.model_dump(mode="json")},
        response_model=AccountResponse,
        operation=lambda: execute(command),
        dry_run=dry_run,
    )
    return Status(write_status(dry_run, done=200), result)
