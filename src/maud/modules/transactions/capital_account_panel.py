"""Painel da conta padrão, apresentado na aba Contas sem inverter as camadas."""

from typing import Any
from uuid import UUID

from django.contrib.auth.models import AbstractBaseUser, AnonymousUser

from maud.modules.accounts.api import ACCOUNT_ACTIVE, policy_account_options
from maud.modules.transactions.models import CapitalMovementAccount


def capital_account_panel(
    policy_id: UUID, currency: str, user: AbstractBaseUser | AnonymousUser
) -> dict[str, Any]:
    accounts = tuple(
        item
        for item in policy_account_options(policy_id)
        if item.status == ACCOUNT_ACTIVE and item.currency == currency
    )
    account_id = (
        CapitalMovementAccount.objects.filter(policy_id=policy_id, currency_id=currency)
        .values_list("account_id", flat=True)
        .first()
    )
    return {
        "template": "modules/transactions/features/set_capital_movement_account/panel.html",
        "policy_id": policy_id,
        "currency": currency,
        "accounts": accounts,
        "account_id": account_id,
        "can_change": bool(
            getattr(user, "has_perm", lambda _permission: False)(
                "transactions.change_capitalmovementaccount"
            )
        ),
    }
