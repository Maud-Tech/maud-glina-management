"""PATCH /api/v1/accounts/{account_id}: alterar a conta (ADR 0013).

Campo ausente (ou `null`) fica como está; `null` em `broker_id` limpa.
Custodiante, número e moeda só mudam no rascunho (regra da slice).
"""

from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.accounts.domain.account import AccountTerms
from maud.modules.accounts.features.update_account.handler import UpdateAccountCommand, execute
from maud.modules.accounts.features.update_account.schemas import UpdateAccountRequest
from maud.modules.accounts.queries import get_account
from maud.modules.accounts.responses import AccountResponse, account_response
from maud.modules.accounts.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor

NULLABLE = ("broker_id",)


@router.patch(
    "/accounts/{account_id}",
    response={200: AccountResponse},
    summary="Alterar conta",
    auth=WRITE_KEY,
)
def patch_account(
    request: HttpRequest,
    account_id: UUID,
    body: UpdateAccountRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[AccountResponse]:
    actor_id = api_actor(request)

    def operation() -> AccountResponse:
        current = account_response(get_account(account_id)).model_dump()
        sent = body.model_dump(exclude_unset=True, exclude={"reason"})
        merged = {
            **current,
            **{
                name: value for name, value in sent.items() if value is not None or name in NULLABLE
            },
        }
        terms = AccountTerms(
            **{name: merged[name] for name in AccountTerms.__dataclass_fields__ if name in merged}
        )
        return execute(
            UpdateAccountCommand(
                actor_id=actor_id,
                account_id=account_id,
                custodian_id=merged["custodian_id"],
                broker_id=merged["broker_id"],
                currency=merged["currency"],
                terms=terms,
                reason=body.reason,
            )
        )

    result = run_api_write(
        request,
        operation_name="accounts_patch_account",
        idempotency_key=idempotency_key,
        payload={"account_id": str(account_id), **body.model_dump(mode="json", exclude_unset=True)},
        response_model=AccountResponse,
        operation=operation,
        dry_run=dry_run,
    )
    return Status(write_status(dry_run, done=200), result)
