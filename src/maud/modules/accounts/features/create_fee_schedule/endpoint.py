"""POST /api/v1/fee-schedules: nova versão da tabela de custo de um prestador (ADR 0013).

Dona: a apólice (`policy_id`) ou a conta (`account_id`), exatamente uma. A tabela nunca muda
depois de gravada: mudar é gravar a próxima versão.
"""

from typing import Annotated

from django.http import HttpRequest
from ninja import Header, Status

from maud.modules.accounts.features.create_fee_schedule.handler import (
    CreateFeeScheduleCommand,
    execute,
)
from maud.modules.accounts.features.create_fee_schedule.schemas import CreateFeeScheduleRequest
from maud.modules.accounts.responses import FeeScheduleResponse
from maud.modules.accounts.router import router
from maud.shared.api_writes import run_api_write, write_status
from maud.shared.http import WRITE_KEY, api_actor


@router.post(
    "/fee-schedules",
    response={200: FeeScheduleResponse, 201: FeeScheduleResponse},
    summary="Gravar tabela de custo",
    auth=WRITE_KEY,
)
def post_fee_schedule(
    request: HttpRequest,
    body: CreateFeeScheduleRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    dry_run: bool = False,
) -> Status[FeeScheduleResponse]:
    command = CreateFeeScheduleCommand(
        actor_id=api_actor(request),
        effective_from=body.effective_from,
        terms=body.to_terms(),
        policy_id=body.policy_id,
        account_id=body.account_id,
        provider_id=body.provider_id,
        reason=body.reason,
    )
    result = run_api_write(
        request,
        operation_name="accounts_post_fee_schedule",
        idempotency_key=idempotency_key,
        payload=body.model_dump(mode="json"),
        response_model=FeeScheduleResponse,
        operation=lambda: execute(command),
        dry_run=dry_run,
    )
    return Status(write_status(dry_run), result)
