"""Desvincular um prestador da apólice ou da conta. Slice de COMANDO (tela, com login).

O vínculo é encerrado (não apagado). As tabelas de custo dele ficam no histórico; sem vínculo, ele
não ganha versão nova de custo.
Passo a passo:
    1. trava o vínculo; já encerrado não muda
    2. encerra e grava a linha de histórico (com o motivo) na mesma transação

Erros: 404 service_link_not_found
       422 service_link_ended
"""

from dataclasses import dataclass
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction

from maud.modules.accounts.history import link_snapshot, record_change
from maud.modules.accounts.models import AccountChange, ServiceLink
from maud.shared.clock import get_clock
from maud.shared.errors import DomainError, NotFoundError


@dataclass(frozen=True)
class UnlinkServiceProviderCommand:
    actor_id: int
    link_id: UUID
    reason: str = ""


def execute(command: UnlinkServiceProviderCommand) -> UUID:
    with transaction.atomic():
        # 1. Trava
        try:
            link = ServiceLink.objects.select_for_update().get(pk=command.link_id)
        except (ServiceLink.DoesNotExist, ValidationError):
            raise NotFoundError("Vínculo não encontrado.", code="service_link_not_found") from None
        if link.ended_at is not None:
            raise DomainError("Esse vínculo já foi encerrado.", code="service_link_ended")

        # 2. Encerra + histórico
        link.ended_at = get_clock().now()
        link.save(update_fields=["ended_at"])
        snapshot = link_snapshot(link)
        record_change(
            policy_id=link.policy_id,
            account_id=link.account_id,
            object_type=AccountChange.ObjectType.SERVICE_LINK,
            object_id=link.id,
            action=AccountChange.Action.ENDED,
            changes={name: [value, None] for name, value in snapshot.items()},
            actor_id=command.actor_id,
            reason=command.reason,
        )
    return link.id
