"""Pré-requisitos de aportes e resgates automáticos, expostos ao cadastro de produtos."""

from uuid import UUID

from maud.modules.accounts.api import (
    ACCOUNT_ACTIVE,
    PolicyAccountOption,
    policy_account_options_by_id,
)
from maud.modules.assets.api import cash_asset_id
from maud.modules.products.api import CapitalMovementReadiness
from maud.modules.transactions.models import CapitalMovementAccount


def capital_movement_readiness(
    policies: list[tuple[UUID, str]],
) -> dict[UUID, CapitalMovementReadiness]:
    defaults = dict(
        CapitalMovementAccount.objects.filter(
            policy_id__in=[item[0] for item in policies]
        ).values_list("policy_id", "account_id")
    )
    currencies = {currency for _, currency in policies}
    cash_assets = {currency for currency in currencies if cash_asset_id(currency) is not None}
    accounts = policy_account_options_by_id(list(defaults.values()))
    return {
        policy_id: _readiness_for_policy(policy_id, currency, defaults, accounts, cash_assets)
        for policy_id, currency in policies
    }


def _readiness_for_policy(
    policy_id: UUID,
    currency: str,
    defaults: dict[UUID, UUID],
    accounts: dict[UUID, PolicyAccountOption],
    cash_assets: set[str],
) -> CapitalMovementReadiness:
    default_account_id = defaults.get(policy_id)
    account = accounts.get(default_account_id) if default_account_id is not None else None
    return CapitalMovementReadiness(
        has_default_account=(
            account is not None
            and account.status == ACCOUNT_ACTIVE
            and account.currency == currency
        ),
        has_cash_asset=currency in cash_assets,
    )
