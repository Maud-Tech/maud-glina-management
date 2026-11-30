"""Formato de saída comum às slices do módulo."""

from datetime import datetime
from uuid import UUID

from ninja import Schema

from maud.modules.providers.models import ServiceProvider


class ProviderResponse(Schema):
    id: UUID
    entity_id: UUID
    name: str
    roles: list[str]
    swift_bic: str
    notes: str
    archived_at: datetime | None


def provider_response(provider: ServiceProvider, name: str) -> ProviderResponse:
    return ProviderResponse(
        id=provider.id,
        entity_id=provider.entity_id,
        name=name,
        roles=sorted(provider.roles),
        swift_bic=provider.swift_bic,
        notes=provider.notes,
        archived_at=provider.archived_at,
    )
