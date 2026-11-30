"""Encerrar as contas das apólices expiradas. Slice de JOB (Worker, sem usuário).

Apólice expirada encerra as contas dela (o products não conhece contas; quem confere é este
job, de hora em hora). Cada conta é travada e encerrada com a linha de histórico, feita pelo
sistema. Rodar de novo não faz nada: conta encerrada fica de fora. Devolve quantas encerrou.
"""

from django.db import transaction

from maud.modules.accounts.domain.account import AccountStatus
from maud.modules.accounts.history import record_change
from maud.modules.accounts.models import AccountChange, PolicyAccount
from maud.modules.products.api import expired_policy_ids

REASON = "Apólice expirada: conta encerrada pelo sistema."


def execute() -> int:
    closed = 0
    open_ids = list(
        PolicyAccount.objects.filter(policy_id__in=expired_policy_ids())
        .exclude(status=AccountStatus.CLOSED.value)
        .values_list("id", flat=True)
    )
    for account_id in open_ids:
        with transaction.atomic():
            account = PolicyAccount.objects.select_for_update().get(pk=account_id)
            if account.status == AccountStatus.CLOSED.value:
                continue
            before = account.status
            account.status = AccountStatus.CLOSED.value
            account.save(update_fields=["status", "updated_at"])
            record_change(
                policy_id=account.policy_id,
                account_id=account.id,
                object_type=AccountChange.ObjectType.ACCOUNT,
                object_id=account.id,
                action=AccountChange.Action.STATUS_CHANGED,
                changes={"status": [before, AccountStatus.CLOSED.value]},
                actor_id=None,
                reason=REASON,
            )
            closed += 1
    return closed
