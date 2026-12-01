"""Leituras repetidas do módulo. Apólice e prestador vêm das fachadas dos módulos donos."""

from datetime import date
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db.models import Q, QuerySet

from maud.modules.accounts.models import FeeSchedule, PolicyAccount, ServiceLink
from maud.modules.entities.api import reference_queryset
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


def check_currency(code: str) -> str:
    """Moeda ativa do cadastro (módulo entities)."""
    clean = code.strip().upper()
    if not reference_queryset("currency").filter(pk=clean, active=True).exists():
        raise DomainError(
            f"Moeda desconhecida ou inativa: {code}.", code="account_currency_invalid"
        )
    return clean


def owner_fees(
    *,
    policy_id: UUID | None = None,
    account_id: UUID | None = None,
    provider_id: UUID | None = None,
) -> QuerySet[FeeSchedule]:
    """Versões de uma dona (a conta ou a própria apólice); com `provider_id`, só as dele."""
    if account_id is not None:
        fees = FeeSchedule.objects.filter(account_id=account_id)
    else:
        assert policy_id is not None
        fees = FeeSchedule.objects.filter(policy_id=policy_id, account__isnull=True)
    return fees if provider_id is None else fees.filter(provider_id=provider_id)


def latest_fee(
    *,
    policy_id: UUID | None = None,
    account_id: UUID | None = None,
    provider_id: UUID | None = None,
) -> FeeSchedule | None:
    fees = owner_fees(policy_id=policy_id, account_id=account_id, provider_id=provider_id)
    return fees.order_by("-version").first()


def fee_in_force(
    on: date,
    *,
    policy_id: UUID | None = None,
    account_id: UUID | None = None,
    provider_id: UUID | None = None,
) -> FeeSchedule | None:
    """A versão da tabela de custo do prestador que vale no dia `on`."""
    fees = owner_fees(policy_id=policy_id, account_id=account_id, provider_id=provider_id)
    return fees.filter(effective_from__lte=on).order_by("-effective_from").first()


def open_links(
    *, policy_id: UUID | None = None, account_id: UUID | None = None
) -> QuerySet[ServiceLink]:
    """Vínculos em aberto da conta ou da própria apólice (sem as contas)."""
    links = ServiceLink.objects.filter(ended_at__isnull=True)
    if account_id is not None:
        return links.filter(account_id=account_id)
    assert policy_id is not None
    return links.filter(policy_id=policy_id, account__isnull=True)


def fees_in_force_bulk(
    on: date, *, policy_ids: list[UUID], account_ids: list[UUID]
) -> list[FeeSchedule]:
    """A versão em vigor no dia de cada (dona, prestador), para muitas donas numa consulta só.

    Donas: as apólices (`policy_ids`, custo da própria apólice) e as contas (`account_ids`).
    Usa DISTINCT ON do Postgres: a versão mais recente até `on` de cada par.
    """
    owners = Q(policy_id__in=policy_ids, account__isnull=True) | Q(account_id__in=account_ids)
    return list(
        FeeSchedule.objects.filter(owners, effective_from__lte=on)
        .order_by("policy_id", "account_id", "provider_id", "-effective_from")
        .distinct("policy_id", "account_id", "provider_id")
    )


def open_links_bulk(*, policy_ids: list[UUID], account_ids: list[UUID]) -> list[ServiceLink]:
    """Vínculos em aberto de muitas apólices (só da apólice) e contas, numa consulta só."""
    owners = Q(policy_id__in=policy_ids, account__isnull=True) | Q(account_id__in=account_ids)
    return list(ServiceLink.objects.filter(owners, ended_at__isnull=True))
