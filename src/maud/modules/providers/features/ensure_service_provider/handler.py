"""Garantir que a empresa é prestador com os papéis pedidos. Slice de COMANDO.

Usada pelo cadastro básico de um ambiente (`onboarding.seed_environment`), que roda de novo sem
duplicar nada, inclusive em produção.

Passo a passo:
    1. a empresa ainda não é prestador: cadastra com os papéis (`register_service_provider`)
    2. já é prestador: acrescenta só os papéis que faltam (`update_service_provider`), mantendo
       BIC/SWIFT, observações e os papéis que ela já tinha. Nada sai.

Erros: os das duas slices (ex.: 409 provider_structurer_taken, 422 provider_archived).
"""

from dataclasses import dataclass
from uuid import UUID

from maud.modules.providers.features.register_service_provider.handler import (
    RegisterServiceProviderCommand,
)
from maud.modules.providers.features.register_service_provider.handler import (
    execute as register_service_provider,
)
from maud.modules.providers.features.update_service_provider.handler import (
    UpdateServiceProviderCommand,
)
from maud.modules.providers.features.update_service_provider.handler import (
    execute as update_service_provider,
)
from maud.modules.providers.models import ServiceProvider


@dataclass(frozen=True)
class EnsureServiceProviderCommand:
    actor_id: int
    entity_id: UUID
    roles: tuple[str, ...]
    reason: str = "Cadastro básico do ambiente."


@dataclass(frozen=True)
class EnsuredServiceProvider:
    id: UUID
    created: bool
    added_roles: tuple[str, ...] = ()


def execute(command: EnsureServiceProviderCommand) -> EnsuredServiceProvider:
    current = ServiceProvider.objects.filter(entity_id=command.entity_id).first()
    # 1. Ainda não é prestador
    if current is None:
        created = register_service_provider(
            RegisterServiceProviderCommand(
                actor_id=command.actor_id, entity_id=command.entity_id, roles=command.roles
            )
        )
        return EnsuredServiceProvider(created.id, True, tuple(command.roles))
    # 2. Só acrescenta o que falta
    missing = tuple(role for role in command.roles if role not in current.roles)
    if missing:
        update_service_provider(
            UpdateServiceProviderCommand(
                actor_id=command.actor_id,
                provider_id=current.id,
                roles=(*current.roles, *missing),
                swift_bic=current.swift_bic,
                notes=current.notes,
                reason=command.reason,
            )
        )
    return EnsuredServiceProvider(current.id, False, missing)
