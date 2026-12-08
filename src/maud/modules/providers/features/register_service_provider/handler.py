"""Cadastrar um prestador com seus papéis. Slice de COMANDO (tela, com login).

Passo a passo:
    1. valida papéis e BIC/SWIFT (domain/provider.py)
    2. a empresa existe no entities e é pessoa jurídica
    3. uma empresa, um prestador: papel novo entra pela update_service_provider; só uma
       estruturadora na instalação
    4. grava o prestador e a linha de histórico na mesma transação

Erros: 422 provider_roles_required, provider_role_unknown, provider_bic_invalid,
           provider_entity_not_found, provider_must_be_company
       409 provider_already_registered, provider_structurer_taken
"""

from dataclasses import dataclass, field
from uuid import UUID

from django.db import transaction

from maud.modules.providers.domain.provider import normalize_bic, validate_roles
from maud.modules.providers.history import (
    changed_fields,
    provider_snapshot,
    record_provider_change,
)
from maud.modules.providers.models import ProviderChange, ServiceProvider
from maud.modules.providers.queries import check_single_structurer, company_name
from maud.modules.providers.responses import ProviderResponse, provider_response
from maud.shared.errors import ConflictError


@dataclass(frozen=True)
class RegisterServiceProviderCommand:
    actor_id: int
    entity_id: UUID
    roles: tuple[str, ...] = field(default_factory=tuple)
    swift_bic: str = ""
    notes: str = ""


def execute(command: RegisterServiceProviderCommand) -> ProviderResponse:
    # 1. Valida
    roles = validate_roles(command.roles)
    bic = normalize_bic(command.swift_bic)

    with transaction.atomic():
        # 2. Empresa jurídica
        name = company_name(command.entity_id)

        # 3. Uma empresa, um prestador
        if ServiceProvider.objects.filter(entity_id=command.entity_id).exists():
            raise ConflictError(
                f"{name} já está no cadastro de prestadores.", code="provider_already_registered"
            )
        check_single_structurer(roles)

        # 4. Grava + histórico
        provider = ServiceProvider.objects.create(
            entity_id=command.entity_id,
            roles=list(roles),
            swift_bic=bic,
            notes=command.notes.strip(),
        )
        record_provider_change(
            provider_id=provider.id,
            action=ProviderChange.Action.CREATED,
            changes=changed_fields({}, provider_snapshot(provider)),
            actor_id=command.actor_id,
        )

    return provider_response(provider, name)
