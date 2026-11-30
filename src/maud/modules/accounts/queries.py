"""Leituras repetidas do módulo. Apólice e prestador vêm das fachadas dos módulos donos."""

from datetime import date
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db.models import QuerySet

from maud.modules.accounts.models import FeeSchedule, PolicyAccount
from maud.modules.products.api import PolicyView, policy_view
from maud.modules.providers.api import ProviderView, provider_view
from maud.shared.errors import DomainError, NotFoundError


def get_account(account_id: UUID, *, for_update: bool = False) -> PolicyAccount:
    accounts = PolicyAccount.objects.select_for_update() if for_update else PolicyAccount.objects
    try:
        return accounts.get(pk=account_id)
    except (PolicyAccount.DoesNotExist, ValidationError):
        raise NotFoundError("Conta não encontrada.", code="account_not_found") from None


def get_policy(policy_id: UUID) -> PolicyView:
    policy = policy_view(policy_id)
    if policy is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")
    return policy


def get_provider(provider_id: UUID) -> ProviderView:
    provider = provider_view(provider_id)
    if provider is None:
        raise DomainError("Prestador não encontrado.", code="provider_not_found")
    return provider


def owner_fees(
    *, policy_id: UUID | None = None, account_id: UUID | None = None
) -> QuerySet[FeeSchedule]:
    """Versões de uma dona: a conta (custodiante) ou a própria apólice (seguradora)."""
    if account_id is not None:
        return FeeSchedule.objects.filter(account_id=account_id)
    assert policy_id is not None
    return FeeSchedule.objects.filter(policy_id=policy_id, account__isnull=True)


def latest_fee(
    *, policy_id: UUID | None = None, account_id: UUID | None = None
) -> FeeSchedule | None:
    return owner_fees(policy_id=policy_id, account_id=account_id).order_by("-version").first()


def fee_in_force(
    on: date, *, policy_id: UUID | None = None, account_id: UUID | None = None
) -> FeeSchedule | None:
    """A versão da tabela de custo que vale no dia `on`."""
    fees = owner_fees(policy_id=policy_id, account_id=account_id)
    return fees.filter(effective_from__lte=on).order_by("-effective_from").first()
