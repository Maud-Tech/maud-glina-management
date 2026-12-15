"""Escolhe uma conta ativa da apólice para pagar custos em uma moeda."""

from dataclasses import dataclass
from uuid import UUID

from django.db import transaction

from maud.modules.accounts.domain.account import AccountStatus
from maud.modules.accounts.features.set_cost_payment_account.schemas import (
    CostPaymentAccountResponse,
)
from maud.modules.accounts.models import AccountChange, CostPaymentAccount
from maud.modules.accounts.queries import get_account, get_policy
from maud.shared.clock import get_clock
from maud.shared.errors import DomainError


@dataclass(frozen=True)
class SetCostPaymentAccountCommand:
    actor_id: int
    policy_id: UUID
    currency: str
    account_id: UUID


@transaction.atomic
def execute(command: SetCostPaymentAccountCommand) -> CostPaymentAccountResponse:
    get_policy(command.policy_id)
    account = get_account(command.account_id, for_update=True)
    if account.policy_id != command.policy_id:
        raise DomainError(
            "A conta pagadora deve pertencer à apólice.", code="cost_payment_account_wrong_policy"
        )
    if account.currency_id != command.currency:
        raise DomainError(
            "A moeda da conta pagadora não corresponde à configuração.",
            code="cost_payment_account_wrong_currency",
        )
    if account.status != AccountStatus.ACTIVE:
        raise DomainError(
            "A conta pagadora deve estar ativa.", code="cost_payment_account_not_active"
        )
    configured, created = CostPaymentAccount.objects.update_or_create(
        policy_id=command.policy_id,
        currency_id=command.currency,
        defaults={"account_id": command.account_id},
    )
    AccountChange.objects.create(
        policy_id=command.policy_id,
        account_id=command.account_id,
        object_type=AccountChange.ObjectType.COST_PAYMENT_ACCOUNT,
        object_id=configured.id,
        action=AccountChange.Action.CREATED if created else AccountChange.Action.UPDATED,
        changes={"currency": command.currency, "account_id": str(command.account_id)},
        reason="Conta pagadora padrão de custos",
        changed_by_id=command.actor_id,
        changed_at=get_clock().now(),
    )
    return CostPaymentAccountResponse(
        policy_id=command.policy_id,
        currency=command.currency,
        account_id=command.account_id,
    )
