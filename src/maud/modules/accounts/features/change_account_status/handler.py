"""Ativar, inativar ou encerrar a conta. Slice de COMANDO (tela, com login).

Passo a passo:
    1. trava a conta
    2. confere a mudança (domain/account.py): ativar exige apólice ativa e tabela de custo do
       custodiante em vigor hoje
    3. grava o status e a linha de histórico (com o motivo) na mesma transação

Erros: 404 account_not_found
       422 account_status_unknown, account_status_unchanged, account_status_change_not_allowed,
           account_policy_not_active, account_activation_requires_custodian_fee
"""

from dataclasses import dataclass
from uuid import UUID

from django.db import transaction

from maud.modules.accounts.domain.account import AccountStatus, check_status_change
from maud.modules.accounts.history import record_change
from maud.modules.accounts.models import AccountChange
from maud.modules.accounts.queries import fee_in_force, get_account, get_policy
from maud.modules.accounts.responses import AccountResponse, account_response
from maud.modules.products.api import POLICY_ACTIVE
from maud.shared.clock import get_clock
from maud.shared.errors import DomainError


@dataclass(frozen=True)
class ChangeAccountStatusCommand:
    actor_id: int
    account_id: UUID
    status: str
    reason: str = ""


def execute(command: ChangeAccountStatusCommand) -> AccountResponse:
    if command.status not in AccountStatus.__members__:
        raise DomainError(f"Status desconhecido: {command.status}.", code="account_status_unknown")
    target = AccountStatus(command.status)

    with transaction.atomic():
        # 1. Trava
        account = get_account(command.account_id, for_update=True)
        current = AccountStatus(account.status)

        # 2. Confere
        today = get_clock().now().date()
        policy = get_policy(account.policy_id)
        check_status_change(
            current,
            target,
            policy_active=policy.status == POLICY_ACTIVE,
            has_custodian_fee=fee_in_force(
                today, account_id=account.id, provider_id=account.custodian_id
            )
            is not None,
        )

        # 3. Grava + histórico
        account.status = target.value
        account.save(update_fields=["status", "updated_at"])
        record_change(
            policy_id=account.policy_id,
            account_id=account.id,
            object_type=AccountChange.ObjectType.ACCOUNT,
            object_id=account.id,
            action=AccountChange.Action.STATUS_CHANGED,
            changes={"status": [current.value, target.value]},
            actor_id=command.actor_id,
            reason=command.reason,
        )

    return account_response(account)
