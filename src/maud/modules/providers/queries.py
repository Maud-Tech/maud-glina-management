"""Leituras repetidas do módulo. A empresa vem do entities, só pela fachada dele."""

from uuid import UUID

from django.core.exceptions import ValidationError

from maud.modules.entities.api import reference_queryset
from maud.modules.providers.models import ServiceProvider
from maud.shared.errors import DomainError, NotFoundError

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


def entity_names(entity_ids: list[UUID]) -> dict[UUID, str]:
    rows = reference_queryset("entity").filter(pk__in=entity_ids).values("id", "display_name")
    return {row["id"]: row["display_name"] for row in rows}
