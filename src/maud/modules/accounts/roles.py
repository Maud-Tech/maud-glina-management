"""Conferência dos prestadores de uma conta: ativos e com o papel certo (fachada do providers)."""

from uuid import UUID

from maud.modules.accounts.queries import get_provider
from maud.modules.providers.api import BROKER, CUSTODIAN, ProviderView
from maud.shared.errors import DomainError


def _check(provider_id: UUID, role: str, label: str) -> ProviderView:
    provider = get_provider(provider_id)
    if provider.archived:
        raise DomainError(f"{provider.name} está arquivado.", code="provider_archived")
    if role not in provider.roles:
        raise DomainError(
            f"{provider.name} não está cadastrado como {label}.", code="provider_role_missing"
        )
    return provider


def check_custodian_provider(provider_id: UUID) -> ProviderView:
    return _check(provider_id, CUSTODIAN, "custodiante")


def check_broker_provider(provider_id: UUID) -> ProviderView:
    return _check(provider_id, BROKER, "corretora")
