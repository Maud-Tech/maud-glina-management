"""Trocar o prestador de um papel da apólice (botão Alterar). Slice de COMANDO (tela e API).

Encerrar o vínculo atual e vincular o novo no mesmo papel, numa transação: as duas slices que já
existem (`unlink_service_provider` e `link_service_provider`), sem regra nova (ADR 0014).
O atual sai na data de saída (entre o dia do vínculo e hoje); versões de custo e histórico ficam.
Passo a passo:
    1. trava o vínculo atual
    2. encerra o atual com a data de saída e o motivo
    3. vincula o novo no mesmo papel e na mesma apólice

Erros: os das duas slices (ex.: 422 service_link_ended, service_link_exit_date_invalid,
       provider_role_missing; 409 service_link_exists quando o novo é o mesmo prestador)
"""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction

from maud.modules.accounts.features.link_service_provider.handler import (
    LinkResult,
    LinkServiceProviderCommand,
)
from maud.modules.accounts.features.link_service_provider.handler import execute as link
from maud.modules.accounts.features.unlink_service_provider.handler import (
    UnlinkServiceProviderCommand,
)
from maud.modules.accounts.features.unlink_service_provider.handler import execute as unlink
from maud.modules.accounts.models import PolicyProvider
from maud.shared.errors import ConflictError, NotFoundError


@dataclass(frozen=True)
class ReplaceServiceProviderCommand:
    actor_id: int
    link_id: UUID
    provider_id: UUID
    exit_date: date
    reason: str = ""


def execute(command: ReplaceServiceProviderCommand) -> LinkResult:
    with transaction.atomic():
        # 1. Trava o atual
        try:
            current = PolicyProvider.objects.select_for_update().get(pk=command.link_id)
        except (PolicyProvider.DoesNotExist, ValidationError):
            raise NotFoundError("Vínculo não encontrado.", code="service_link_not_found") from None
        if current.provider_id == command.provider_id:
            raise ConflictError(
                "O prestador escolhido já está neste papel.", code="service_link_exists"
            )

        # 2. Encerra o atual
        unlink(
            UnlinkServiceProviderCommand(
                actor_id=command.actor_id,
                link_id=current.id,
                exit_date=command.exit_date,
                reason=command.reason,
            )
        )

        # 3. Vincula o novo no mesmo papel
        return link(
            LinkServiceProviderCommand(
                actor_id=command.actor_id,
                provider_id=command.provider_id,
                role=current.role,
                policy_id=current.policy_id,
            )
        )
