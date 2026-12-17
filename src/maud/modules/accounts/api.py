"""Fachada pública do módulo accounts: a ÚNICA coisa que outros módulos podem importar daqui.

Funções recebem e devolvem tipos simples (nunca models do ORM).
Mudar uma assinatura deste arquivo é mudança de contrato entre frentes: combine antes.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from django.db.models import Q

from maud.modules.accounts.domain.account import AccountStatus
from maud.modules.accounts.features.change_account_status.handler import (
    ChangeAccountStatusCommand,
)
from maud.modules.accounts.features.change_account_status.handler import (
    execute as _change_account_status,
)
from maud.modules.accounts.features.create_fee_schedule.handler import CreateFeeScheduleCommand
from maud.modules.accounts.features.create_fee_schedule.handler import (
    execute as _create_fee_schedule,
)
from maud.modules.accounts.features.create_fee_schedule.schemas import FeeTermsRequest
from maud.modules.accounts.features.get_operations_panel.handler import (
    SITUATIONS,
    CostShare,
    MonthlyCost,
    OperationsPanel,
    Option,
    PanelFilters,
    PanelPolicy,
    TargetRange,
)
from maud.modules.accounts.features.get_operations_panel.handler import (
    execute as _operations_panel,
)
from maud.modules.accounts.features.link_service_provider.handler import (
    LinkServiceProviderCommand,
)
from maud.modules.accounts.features.link_service_provider.handler import (
    execute as _link_service_provider,
)
from maud.modules.accounts.features.open_account.handler import OpenAccountCommand
from maud.modules.accounts.features.open_account.handler import execute as _open_account
from maud.modules.accounts.features.open_account.schemas import OpenAccountRequest
from maud.modules.accounts.features.set_cost_payment_account.handler import (
    SetCostPaymentAccountCommand,
)
from maud.modules.accounts.features.set_cost_payment_account.handler import (
    execute as _set_cost_payment_account,
)
from maud.modules.accounts.models import CostPaymentAccount, FeeSchedule, PolicyAccount
from maud.modules.accounts.responses import AccountResponse, FeeScheduleResponse
from maud.modules.accounts.screen_extensions import (
    PolicyAccountsPanel,
    register_policy_accounts_panel,
)

ACCOUNT_ACTIVE = AccountStatus.ACTIVE.value

__all__ = [
    "ACCOUNT_ACTIVE",
    "SITUATIONS",
    "AccountResponse",
    "CostRule",
    "CostShare",
    "FeeScheduleResponse",
    "FeeTermsRequest",
    "MonthlyCost",
    "OpenAccountRequest",
    "OperationsPanel",
    "Option",
    "PanelFilters",
    "PanelPolicy",
    "PolicyAccountOption",
    "PolicyAccountsPanel",
    "TargetRange",
    "change_account_status",
    "cost_payment_account_id",
    "cost_rules_on",
    "create_fee_schedule",
    "link_service_provider",
    "open_account",
    "operations_panel",
    "policy_account_ids",
    "policy_account_options",
    "policy_account_options_by_id",
    "register_policy_accounts_panel",
    "set_cost_payment_account",
]


@dataclass(frozen=True)
class PolicyAccountOption:
    id: UUID
    external_id: str
    currency: str
    status: str
    custodian_name: str


@dataclass(frozen=True)
class CostRule:
    id: UUID
    policy_id: UUID
    account_id: UUID | None
    provider_id: UUID
    currency: str
    effective_from: date
    minimum_amount: Decimal | None
    fixed_amount: Decimal | None
    fixed_period: str
    variable_rate_pct: Decimal | None
    rate_convention: str
    day_count_basis: int
    prorate_partial_periods: bool


def cost_rules_on(policy_id: UUID, on: date) -> tuple[CostRule, ...]:
    """Versão vigente por dona e prestador na data, sem expor models ao processamento."""
    account_ids = list(
        PolicyAccount.objects.filter(policy_id=policy_id).values_list("id", flat=True)
    )
    candidates = FeeSchedule.objects.filter(
        Q(policy_id=policy_id, account__isnull=True) | Q(account_id__in=account_ids),
        effective_from__lte=on,
    ).order_by("policy_id", "account_id", "provider_id", "-effective_from")
    selected: dict[tuple[UUID | None, UUID], FeeSchedule] = {}
    for fee in candidates:
        selected.setdefault((fee.account_id, fee.provider_id), fee)
    return tuple(
        CostRule(
            id=fee.id,
            policy_id=policy_id,
            account_id=fee.account_id,
            provider_id=fee.provider_id,
            currency=fee.currency_id,
            effective_from=fee.effective_from,
            minimum_amount=fee.minimum_amount,
            fixed_amount=fee.fixed_amount,
            fixed_period=fee.fixed_period,
            variable_rate_pct=fee.variable_rate_pct,
            rate_convention=fee.rate_convention,
            day_count_basis=fee.day_count_basis,
            prorate_partial_periods=fee.prorate_partial_periods,
        )
        for fee in selected.values()
    )


def cost_payment_account_id(policy_id: UUID, currency: str) -> UUID | None:
    """Conta pagadora padrão da apólice e moeda."""
    return (
        CostPaymentAccount.objects.filter(policy_id=policy_id, currency_id=currency)
        .values_list("account_id", flat=True)
        .first()
    )


def set_cost_payment_account(
    actor_id: int, policy_id: UUID, currency: str, account_id: UUID
) -> None:
    """Escolhe a conta ativa que paga os custos da apólice nessa moeda (mesma slice da tela)."""
    _set_cost_payment_account(
        SetCostPaymentAccountCommand(
            actor_id=actor_id, policy_id=policy_id, currency=currency, account_id=account_id
        )
    )


def policy_account_options(policy_id: UUID) -> tuple[PolicyAccountOption, ...]:
    """Contas da apólice para seletores operacionais, sem expor ORM."""
    accounts = (
        PolicyAccount.objects.filter(policy_id=policy_id)
        .select_related("custodian__entity")
        .order_by("external_id")
    )
    return tuple(
        PolicyAccountOption(
            id=account.id,
            external_id=account.external_id,
            currency=account.currency_id,
            status=account.status,
            custodian_name=account.custodian.entity.display_name,
        )
        for account in accounts
    )


def policy_account_options_by_id(account_ids: list[UUID]) -> dict[UUID, PolicyAccountOption]:
    """Contas operacionais em lote, para validações sem uma consulta por apólice."""
    return {
        account.id: PolicyAccountOption(
            id=account.id,
            external_id=account.external_id,
            currency=account.currency_id,
            status=account.status,
            custodian_name=account.custodian.entity.display_name,
        )
        for account in PolicyAccount.objects.filter(id__in=account_ids).select_related(
            "custodian__entity"
        )
    }


def operations_panel(filters: PanelFilters | None = None) -> OperationsPanel:
    """Números do painel operacional (usado pela casca `web`), com filtros opcionais. Só lê."""
    return _operations_panel(filters)


def policy_account_ids(policy_id: UUID) -> tuple[UUID, ...]:
    """IDs das contas da apólice, sem expor models do ORM."""
    return tuple(PolicyAccount.objects.filter(policy_id=policy_id).values_list("id", flat=True))


# --- Escrita (ADR 0013): as mesmas slices da tela, para a criação completa (`onboarding`). ---


def open_account(actor_id: int, policy_id: UUID, request: OpenAccountRequest) -> AccountResponse:
    """Conta da apólice em rascunho (slice `open_account`)."""
    return _open_account(
        OpenAccountCommand(
            actor_id=actor_id,
            policy_id=policy_id,
            custodian_id=request.custodian_id,
            broker_id=request.broker_id,
            currency=request.currency,
            terms=request.to_terms(),
        )
    )


def create_fee_schedule(
    actor_id: int,
    request: FeeTermsRequest,
    *,
    policy_id: UUID | None = None,
    account_id: UUID | None = None,
    provider_id: UUID | None = None,
) -> FeeScheduleResponse:
    """Tabela de custo da apólice ou da conta (slice `create_fee_schedule`)."""
    effective_from: date = request.effective_from
    return _create_fee_schedule(
        CreateFeeScheduleCommand(
            actor_id=actor_id,
            effective_from=effective_from,
            terms=request.to_terms(),
            policy_id=policy_id,
            account_id=account_id,
            provider_id=provider_id,
            reason=request.reason,
        )
    )


def link_service_provider(actor_id: int, policy_id: UUID, provider_id: UUID, role: str) -> None:
    """Vincula o prestador à apólice num papel (slice `link_service_provider`)."""
    _link_service_provider(
        LinkServiceProviderCommand(
            actor_id=actor_id, provider_id=provider_id, role=role, policy_id=policy_id
        )
    )


def change_account_status(
    actor_id: int, account_id: UUID, status: str, reason: str = ""
) -> AccountResponse:
    """Ativar, inativar ou encerrar a conta (slice `change_account_status`)."""
    return _change_account_status(
        ChangeAccountStatusCommand(
            actor_id=actor_id, account_id=account_id, status=status, reason=reason
        )
    )
