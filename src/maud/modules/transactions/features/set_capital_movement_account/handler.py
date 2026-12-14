"""Escolher uma conta ativa da apólice como padrão para uma moeda."""

from dataclasses import dataclass
from uuid import UUID

from maud.modules.accounts.api import ACCOUNT_ACTIVE, policy_account_options
from maud.modules.products.api import policy_view
from maud.modules.transactions.features.set_capital_movement_account.schemas import (
    CapitalMovementAccountResponse,
)
from maud.modules.transactions.models import CapitalMovementAccount
from maud.shared.errors import DomainError, NotFoundError


@dataclass(frozen=True)
class SetCapitalMovementAccountCommand:
    policy_id: UUID
    currency: str
    account_id: UUID


def execute(command: SetCapitalMovementAccountCommand) -> CapitalMovementAccountResponse:
    if policy_view(command.policy_id) is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")
    account = next(
        (
            item
            for item in policy_account_options(command.policy_id)
            if item.id == command.account_id
        ),
        None,
    )
    if account is None:
        raise DomainError(
            "A conta padrão deve pertencer à apólice.", code="capital_account_wrong_policy"
        )
    if account.currency != command.currency:
        raise DomainError(
            "A moeda da conta não corresponde à configuração.",
            code="capital_account_wrong_currency",
        )
    if account.status != ACCOUNT_ACTIVE:
        raise DomainError("A conta padrão deve estar ativa.", code="capital_account_not_active")
    CapitalMovementAccount.objects.update_or_create(
        policy_id=command.policy_id,
        currency_id=command.currency,
        defaults={"account_id": command.account_id},
    )
    return CapitalMovementAccountResponse(
        policy_id=command.policy_id,
        currency=command.currency,
        account_id=command.account_id,
    )
