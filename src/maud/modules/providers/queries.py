"""Leituras repetidas do módulo. A empresa vem do entities, só pela fachada dele."""

from uuid import UUID

from django.core.exceptions import ValidationError

from maud.modules.entities.api import reference_queryset
from maud.modules.providers.domain.provider import ProviderRole
from maud.modules.providers.models import ServiceProvider
from maud.shared.errors import ConflictError, DomainError, NotFoundError

COMPANY_KIND = "COMPANY"  # Entity.Kind.COMPANY do módulo entities


def get_provider(provider_id: UUID, *, for_update: bool = False) -> ServiceProvider:
    providers = (
        ServiceProvider.objects.select_for_update() if for_update else ServiceProvider.objects
    )
    try:
        return providers.get(pk=provider_id)
    except (ServiceProvider.DoesNotExist, ValidationError):
        raise NotFoundError("Prestador não encontrado.", code="provider_not_found") from None


def company_name(entity_id: UUID) -> str:
    """Nome da empresa; recusa entidade que não existe ou que não é pessoa jurídica."""
    row = (
        reference_queryset("entity")
        .filter(pk=entity_id)
        .values("entity_kind", "display_name")
        .first()
    )
    if row is None:
        raise DomainError("Empresa não encontrada no cadastro.", code="provider_entity_not_found")
    if row["entity_kind"] != COMPANY_KIND:
        raise DomainError("Prestador tem de ser pessoa jurídica.", code="provider_must_be_company")
    return str(row["display_name"])


def check_single_structurer(roles: tuple[str, ...], provider_id: UUID | None = None) -> None:
    """A estruturadora é a empresa dona da instalação: só um prestador ativo tem o papel."""
    if ProviderRole.STRUCTURER.value not in roles:
        return
    holders = ServiceProvider.objects.filter(
        roles__contains=[ProviderRole.STRUCTURER.value], archived_at__isnull=True
    )
    if provider_id is not None:
        holders = holders.exclude(pk=provider_id)
    other = holders.values_list("entity_id", flat=True).first()
    if other is not None:
        name = entity_names([other]).get(other, "Outra empresa")
        raise ConflictError(
            f"{name} já é a estruturadora. Só uma empresa pode ter esse papel.",
            code="provider_structurer_taken",
        )


def entity_names(entity_ids: list[UUID]) -> dict[UUID, str]:
    rows = reference_queryset("entity").filter(pk__in=entity_ids).values("id", "display_name")
    return {row["id"]: row["display_name"] for row in rows}
