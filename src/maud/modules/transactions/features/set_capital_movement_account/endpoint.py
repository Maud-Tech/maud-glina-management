from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.transactions.features.set_capital_movement_account.handler import (
    SetCapitalMovementAccountCommand,
    execute,
)
from maud.modules.transactions.features.set_capital_movement_account.schemas import (
    CapitalMovementAccountRequest,
    CapitalMovementAccountResponse,
)
from maud.modules.transactions.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY


@router.put(
    "/policies/{policy_id}/capital-movement-accounts/{currency}",
    response={200: CapitalMovementAccountResponse, 201: CapitalMovementAccountResponse},
    summary="Configurar conta padrão de aportes e resgates",
    auth=WRITE_KEY,
)
def put_capital_movement_account(
    request: HttpRequest,
    policy_id: UUID,
    currency: str,
    body: CapitalMovementAccountRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> Status[CapitalMovementAccountResponse]:
    result = run_api_write(
        request,
        operation_name=f"transactions_put_capital_movement_account:{policy_id}:{currency}",
        idempotency_key=idempotency_key,
        payload={"policy_id": str(policy_id), "currency": currency, **body.model_dump(mode="json")},
        response_model=CapitalMovementAccountResponse,
        operation=lambda: execute(
            SetCapitalMovementAccountCommand(
                policy_id=policy_id, currency=currency, account_id=body.account_id
            )
        ),
    )
    return Status(write_status(False), result)
