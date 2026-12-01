"""Conferência dos prestadores de uma conta ou apólice: ativos e com o papel certo.

Também diz quem pode cobrar numa dona de tabela de custo:
- apólice: a seguradora dela e os prestadores vinculados à apólice;
- conta: o custodiante, a corretora e os prestadores vinculados à conta.
"""

from uuid import UUID

from maud.modules.accounts.models import PolicyAccount
from maud.modules.accounts.queries import get_provider, open_links
from maud.modules.providers.api import BROKER, CUSTODIAN, ProviderView, role_label
from maud.shared.errors import DomainError


def check_provider_role(provider_id: UUID, role: str) -> ProviderView:
    provider = get_provider(provider_id)
    if provider.archived:
        raise DomainError(f"{provider.name} está arquivado.", code="provider_archived")
    if role not in provider.roles:
        raise DomainError(
            f"{provider.name} não está cadastrado como {role_label(role).lower()}.",
            code="provider_role_missing",
        )
    return provider


def check_custodian_provider(provider_id: UUID) -> ProviderView:
    return check_provider_role(provider_id, CUSTODIAN)


def check_broker_provider(provider_id: UUID) -> ProviderView:
    return check_provider_role(provider_id, BROKER)


def account_payers(account: PolicyAccount) -> set[UUID]:
    """Quem pode ter tabela de custo na conta."""
    linked = set(open_links(account_id=account.id).values_list("provider_id", flat=True))
    return {account.custodian_id, *([account.broker_id] if account.broker_id else []), *linked}


def policy_linked_payers(policy_id: UUID) -> set[UUID]:
    """Prestadores vinculados à apólice (a seguradora entra à parte, pela empresa dela)."""
    return set(open_links(policy_id=policy_id).values_list("provider_id", flat=True))
