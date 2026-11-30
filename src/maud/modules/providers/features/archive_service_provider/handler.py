"""Arquivar o prestador (nunca apagar). Slice de COMANDO (tela, com login).

Arquivado sai das listas de escolha; contas e apólices que já o usam continuam como estão.
Erros: 404 provider_not_found
       422 provider_archived
"""

from dataclasses import dataclass
from uuid import UUID

from django.db import transaction

from maud.modules.providers.domain.provider import check_active
from maud.modules.providers.history import record_provider_change
from maud.modules.providers.models import ProviderChange
from maud.modules.providers.queries import company_name, get_provider
from maud.modules.providers.responses import ProviderResponse, provider_response
from maud.shared.clock import get_clock


@dataclass(frozen=True)
class ArchiveServiceProviderCommand:
    actor_id: int
    provider_id: UUID
    reason: str = ""


def execute(command: ArchiveServiceProviderCommand) -> ProviderResponse:
    with transaction.atomic():
        provider = get_provider(command.provider_id, for_update=True)
        check_active(provider.archived_at is not None)
        provider.archived_at = get_clock().now()
        provider.save(update_fields=["archived_at", "updated_at"])
        record_provider_change(
            provider_id=provider.id,
            action=ProviderChange.Action.ARCHIVED,
            changes={"archived_at": [None, provider.archived_at.isoformat()]},
            actor_id=command.actor_id,
            reason=command.reason,
        )

    return provider_response(provider, company_name(provider.entity_id))
