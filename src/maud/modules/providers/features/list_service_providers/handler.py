"""Listar prestadores. Slice de CONSULTA (só lê).

Filtros: papel, trecho do nome da empresa e arquivados (fora, por padrão). Ordem: nome.
"""

from dataclasses import dataclass

from maud.modules.providers.models import ServiceProvider
from maud.modules.providers.queries import entity_names
from maud.modules.providers.responses import ProviderResponse, provider_response


@dataclass(frozen=True)
class ListServiceProvidersQuery:
    role: str | None = None
    search: str | None = None
    include_archived: bool = False


def execute(query: ListServiceProvidersQuery) -> list[ProviderResponse]:
    providers = ServiceProvider.objects.all()
    if query.role:
        providers = providers.filter(roles__contains=[query.role.upper()])
    if not query.include_archived:
        providers = providers.filter(archived_at__isnull=True)
    rows = list(providers)
    names = entity_names([provider.entity_id for provider in rows])
    search = (query.search or "").strip().lower()
    items = [
        provider_response(provider, names.get(provider.entity_id, ""))
        for provider in rows
        if not search or search in names.get(provider.entity_id, "").lower()
    ]
    return sorted(items, key=lambda item: item.name.lower())
