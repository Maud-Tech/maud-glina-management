"""Versões da tabela de custo da apólice ou de uma conta. Slice de CONSULTA (só lê).

Com `provider_id`, só as daquele prestador. Da mais nova para a mais antiga; `in_force` marca
a que vale hoje.
"""

from dataclasses import dataclass
from uuid import UUID

from ninja import Schema

from maud.modules.accounts.queries import fee_in_force, owner_fees
from maud.modules.accounts.responses import FeeScheduleResponse, fee_response
from maud.shared.clock import get_clock


class FeeScheduleItem(Schema):
    fee: FeeScheduleResponse
    in_force: bool


@dataclass(frozen=True)
class ListFeeSchedulesQuery:
    policy_id: UUID | None = None
    account_id: UUID | None = None
    provider_id: UUID | None = None


def execute(query: ListFeeSchedulesQuery) -> list[FeeScheduleItem]:
    owner = {
        "policy_id": query.policy_id,
        "account_id": query.account_id,
        "provider_id": query.provider_id,
    }
    current = fee_in_force(get_clock().now().date(), **owner)
    return [
        FeeScheduleItem(
            fee=fee_response(fee), in_force=current is not None and fee.id == current.id
        )
        for fee in owner_fees(**owner).order_by("-version")
    ]
