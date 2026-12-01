"""Contas de uma apólice. Slice de CONSULTA (só lê).

Cada linha traz custodiante e corretora pelo nome e a versão do custo do custodiante que vale
hoje (vazia se não houver). Ordem: status (abertas primeiro) e número da conta.
"""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from ninja import Schema

from maud.modules.accounts.models import PolicyAccount
from maud.modules.accounts.queries import fee_in_force
from maud.modules.providers.api import provider_names
from maud.shared.clock import get_clock

STATUS_ORDER = {"ACTIVE": 0, "INACTIVE": 1, "DRAFT": 2, "CLOSED": 3}


class AccountListItem(Schema):
    id: UUID
    external_id: str
    account_type: str
    custodian: str
    broker: str | None
    currency: str
    status: str
    effective_from: date
    effective_until: date | None
    fee_version: int | None


@dataclass(frozen=True)
class ListPolicyAccountsQuery:
    policy_id: UUID


def execute(query: ListPolicyAccountsQuery) -> list[AccountListItem]:
    accounts = list(PolicyAccount.objects.filter(policy_id=query.policy_id))
    ids = [a.custodian_id for a in accounts] + [a.broker_id for a in accounts if a.broker_id]
    names = provider_names(ids)
    today = get_clock().now().date()
    items = []
    for account in accounts:
        fee = fee_in_force(today, account_id=account.id, provider_id=account.custodian_id)
        items.append(
            AccountListItem(
                id=account.id,
                external_id=account.external_id,
                account_type=account.account_type,
                custodian=names.get(account.custodian_id, ""),
                broker=names.get(account.broker_id) if account.broker_id else None,
                currency=account.currency_id,
                status=account.status,
                effective_from=account.effective_from,
                effective_until=account.effective_until,
                fee_version=fee.version if fee else None,
            )
        )
    return sorted(items, key=lambda item: (STATUS_ORDER[item.status], item.external_id))
