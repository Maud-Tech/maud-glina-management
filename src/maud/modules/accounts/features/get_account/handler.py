"""Ver uma conta com custodiante, corretora e o custo do custodiante que vale hoje.

Slice de CONSULTA (só lê).

Erros: 404 account_not_found
"""

from dataclasses import dataclass
from uuid import UUID

from ninja import Schema

from maud.modules.accounts.queries import fee_in_force, get_account
from maud.modules.accounts.responses import (
    AccountResponse,
    FeeScheduleResponse,
    account_response,
    fee_response,
)
from maud.modules.providers.api import provider_names
from maud.shared.clock import get_clock


class AccountDetail(Schema):
    account: AccountResponse
    custodian: str
    broker: str | None
    fee_in_force: FeeScheduleResponse | None


@dataclass(frozen=True)
class GetAccountQuery:
    account_id: UUID


def execute(query: GetAccountQuery) -> AccountDetail:
    account = get_account(query.account_id)
    names = provider_names(
        [account.custodian_id, *([account.broker_id] if account.broker_id else [])]
    )
    fee = fee_in_force(
        get_clock().now().date(), account_id=account.id, provider_id=account.custodian_id
    )
    return AccountDetail(
        account=account_response(account),
        custodian=names.get(account.custodian_id, ""),
        broker=names.get(account.broker_id) if account.broker_id else None,
        fee_in_force=fee_response(fee) if fee else None,
    )
