"""Fachada pública do módulo providers: a ÚNICA coisa que outros módulos podem importar daqui.

Funções recebem e devolvem tipos simples (nunca models do ORM).
Mudar uma assinatura deste arquivo é mudança de contrato entre frentes: combine antes.
"""

from dataclasses import dataclass
from uuid import UUID

from django.db import transaction

from maud.modules.providers.domain.provider import ProviderRole, check_active
from maud.modules.providers.features.ensure_service_provider.handler import (
    EnsuredServiceProvider,
    EnsureServiceProviderCommand,
)
from maud.modules.providers.features.ensure_service_provider.handler import (
    execute as _ensure_service_provider,
)
from maud.modules.providers.history import (
    changed_fields,
    provider_snapshot,
    record_provider_change,
)
from maud.modules.providers.models import ProviderChange, ServiceProvider
from maud.modules.providers.queries import company_name, entity_names
from maud.shared.errors import DomainError

INSURER = ProviderRole.INSURER.value
CUSTODIAN = ProviderRole.CUSTODIAN.value
BROKER = ProviderRole.BROKER.value
ASSET_MANAGER = ProviderRole.ASSET_MANAGER.value
SECURITIZER = ProviderRole.SECURITIZER.value
STRUCTURER = ProviderRole.STRUCTURER.value
ADMINISTRATOR = ProviderRole.ADMINISTRATOR.value
ROLES = tuple(role.value for role in ProviderRole)


LEGACY_ROLE_LABELS = {"MANAGER": "Gestora de recursos"}  # código antigo, ainda no histórico


def role_label(role: str) -> str:
    return dict(ServiceProvider.Role.choices).get(role) or LEGACY_ROLE_LABELS.get(role, role)


@dataclass(frozen=True)
class ProviderView:
    id: UUID
    entity_id: UUID
    name: str
    roles: tuple[str, ...]
    archived: bool
    swift_bic: str = ""


def provider_choices(role: str) -> list[tuple[str, str]]:
    """Prestadores ativos com o papel, como (id, nome) em ordem de nome: opções de um campo."""
    providers = dict(
        ServiceProvider.objects.filter(
            roles__contains=[role], archived_at__isnull=True
        ).values_list("id", "entity_id")
    )
    names = entity_names(list(providers.values()))
    return sorted(
        ((str(pid), names.get(eid, "")) for pid, eid in providers.items()),
        key=lambda option: option[1].lower(),
    )


def structurer() -> ProviderView | None:
    """A estruturadora: a empresa dona da instalação (só um prestador ativo tem o papel)."""
    provider_id = (
        ServiceProvider.objects.filter(roles__contains=[STRUCTURER], archived_at__isnull=True)
        .values_list("id", flat=True)
        .first()
    )
    return provider_view(provider_id) if provider_id else None


def provider_view(provider_id: UUID) -> ProviderView | None:
    """O prestador como os outros módulos o veem; None se não existe."""
    try:
        provider = ServiceProvider.objects.get(pk=provider_id)
    except (ServiceProvider.DoesNotExist, ValueError):
        return None
    name = entity_names([provider.entity_id]).get(provider.entity_id, "")
    return ProviderView(
        id=provider.id,
        entity_id=provider.entity_id,
        name=name,
        roles=tuple(sorted(provider.roles)),
        archived=provider.archived_at is not None,
        swift_bic=provider.swift_bic,
    )


def provider_names(provider_ids: list[UUID]) -> dict[UUID, str]:
    """Nome da empresa de cada prestador, numa consulta só."""
    providers = dict(
        ServiceProvider.objects.filter(pk__in=provider_ids).values_list("id", "entity_id")
    )
    names = entity_names(list(providers.values()))
    return {provider_id: names.get(entity_id, "") for provider_id, entity_id in providers.items()}


def insurer_provider_id(entity_id: UUID) -> UUID | None:
    """O prestador da empresa, se ela já está no cadastro (ex.: a seguradora da apólice)."""
    return ServiceProvider.objects.filter(entity_id=entity_id).values_list("id", flat=True).first()


def provider_ids_by_entity(entity_ids: list[UUID]) -> dict[UUID, UUID]:
    """O prestador de cada empresa já cadastrada, numa consulta só: {empresa: prestador}."""
    return dict(
        ServiceProvider.objects.filter(entity_id__in=entity_ids).values_list("entity_id", "id")
    )


def ensure_insurer_role(entity_id: UUID, actor_id: int) -> UUID:
    """A empresa vira prestador com o papel de seguradora (cria ou acrescenta o papel).

    Usada ao cadastrar a apólice: toda seguradora de apólice está no cadastro de prestadores.
    Devolve o id do prestador. Recusa empresa que não é jurídica e prestador arquivado.
    """
    with transaction.atomic():
        provider = ServiceProvider.objects.select_for_update().filter(entity_id=entity_id).first()
        if provider is None:
            company_name(entity_id)
            provider = ServiceProvider.objects.create(entity_id=entity_id, roles=[INSURER])
            record_provider_change(
                provider_id=provider.id,
                action=ProviderChange.Action.CREATED,
                changes=changed_fields({}, provider_snapshot(provider)),
                actor_id=actor_id,
                reason="Seguradora de apólice.",
            )
            return provider.id
        try:
            check_active(provider.archived_at is not None)
        except DomainError as error:
            raise DomainError(
                "A seguradora está arquivada no cadastro de prestadores.", code=error.code
            ) from None
        if INSURER not in provider.roles:
            before = provider_snapshot(provider)
            provider.roles = sorted([*provider.roles, INSURER])
            provider.save(update_fields=["roles", "updated_at"])
            record_provider_change(
                provider_id=provider.id,
                action=ProviderChange.Action.UPDATED,
                changes=changed_fields(before, provider_snapshot(provider)),
                actor_id=actor_id,
                reason="Seguradora de apólice.",
            )
        return provider.id


def ensure_service_provider(
    entity_id: UUID, roles: tuple[str, ...], actor_id: int
) -> EnsuredServiceProvider:
    """A empresa vira prestador com os papéis pedidos: cria ou acrescenta o que falta.

    Nunca tira papel nem muda BIC/SWIFT e observações. Usada pelo cadastro básico de um ambiente.
    """
    return _ensure_service_provider(
        EnsureServiceProviderCommand(actor_id=actor_id, entity_id=entity_id, roles=roles)
    )
