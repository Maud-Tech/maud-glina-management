"""Alterar papéis, BIC/SWIFT e observações do prestador. Slice de COMANDO (tela, com login).

Passo a passo:
    1. valida papéis e BIC/SWIFT
    2. trava o prestador; arquivado não muda; só uma estruturadora na instalação
    3. grava só o que mudou, com a linha de histórico na mesma transação

Tirar um papel não mexe nas contas e apólices que já usam o prestador; elas guardam quem era.
Erros: 404 provider_not_found
       422 provider_archived, provider_roles_required, provider_role_unknown, provider_bic_invalid
       409 provider_structurer_taken
"""

from dataclasses import dataclass
from uuid import UUID

from django.db import transaction

from maud.modules.providers.domain.provider import check_active, normalize_bic, validate_roles
from maud.modules.providers.history import (
    changed_fields,
    provider_snapshot,
    record_provider_change,
)
from maud.modules.providers.models import ProviderChange
from maud.modules.providers.queries import check_single_structurer, company_name, get_provider
from maud.modules.providers.responses import ProviderResponse, provider_response


@dataclass(frozen=True)
class UpdateServiceProviderCommand:
    actor_id: int
    provider_id: UUID
    roles: tuple[str, ...]
    swift_bic: str = ""
    notes: str = ""
    reason: str = ""


def execute(command: UpdateServiceProviderCommand) -> ProviderResponse:
    # 1. Valida
    roles = validate_roles(command.roles)
    bic = normalize_bic(command.swift_bic)

    with transaction.atomic():
        # 2. Trava; arquivado não muda
        provider = get_provider(command.provider_id, for_update=True)
        check_active(provider.archived_at is not None)
        check_single_structurer(roles, provider.id)

        # 3. Grava só o que mudou
        before = provider_snapshot(provider)
        provider.roles = list(roles)
        provider.swift_bic = bic
        provider.notes = command.notes.strip()
        changes = changed_fields(before, provider_snapshot(provider))
        if changes:
            provider.save()
            record_provider_change(
                provider_id=provider.id,
                action=ProviderChange.Action.UPDATED,
                changes=changes,
                actor_id=command.actor_id,
                reason=command.reason,
            )

    return provider_response(provider, company_name(provider.entity_id))
