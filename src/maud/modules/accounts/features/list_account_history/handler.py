"""Linha do tempo das contas e tabelas de custo de uma apólice. Slice de CONSULTA (só lê).

Do mais novo para o mais antigo. `changed_by` vazio = feito pelo sistema.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from ninja import Schema

from maud.modules.accounts.models import AccountChange

SYSTEM = "sistema"


class AccountHistoryEntry(Schema):
    changed_at: datetime
    object_type: str
    object_id: UUID
    account_id: UUID | None
    action: str
    changes: dict[str, Any]
    reason: str
    changed_by: str


@dataclass(frozen=True)
class ListAccountHistoryQuery:
    policy_id: UUID
    account_id: UUID | None = None


def execute(query: ListAccountHistoryQuery) -> list[AccountHistoryEntry]:
    changes = AccountChange.objects.filter(policy_id=query.policy_id)
    if query.account_id is not None:
        changes = changes.filter(account_id=query.account_id)
    return [
        AccountHistoryEntry(
            changed_at=change.changed_at,
            object_type=change.object_type,
            object_id=change.object_id,
            account_id=change.account_id,
            action=change.action,
            changes=change.changes,
            reason=change.reason,
            changed_by=change.changed_by.get_username() if change.changed_by else SYSTEM,
        )
        for change in changes.select_related("changed_by").order_by("-changed_at")
    ]
