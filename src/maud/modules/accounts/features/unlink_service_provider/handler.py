"""Desvincular um prestador da apólice ou da conta. Slice de COMANDO (tela, com login).

O vínculo é encerrado (não apagado) com a data de saída: entre o dia do vínculo e hoje. As versões
de custo dele ficam guardadas (antigas e a que valia); sem vínculo, ele não ganha versão nova.
Passo a passo:
    1. trava o vínculo; já encerrado não muda
    2. encerra e grava a linha de histórico (com o motivo) na mesma transação

Erros: 404 service_link_not_found
       422 service_link_ended, service_link_exit_date_invalid
"""

from dataclasses import dataclass
from datetime import date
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
    exit_date: date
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
        now = get_clock().now()
        if not link.created_at.date() <= command.exit_date <= now.date():
            raise DomainError(
                "A data de saída fica entre o dia do vínculo "
                f"({link.created_at.date():%d/%m/%Y}) e hoje.",
                code="service_link_exit_date_invalid",
            )

        # 2. Encerra + histórico (com a data de saída)
        link.ended_at = now
        link.exit_date = command.exit_date
        link.save(update_fields=["ended_at", "exit_date"])
        snapshot = link_snapshot(link)
        changes: dict[str, list[object]] = {name: [value, None] for name, value in snapshot.items()}
        changes["exit_date"] = [None, command.exit_date]
        record_change(
            policy_id=link.policy_id,
            account_id=link.account_id,
            object_type=AccountChange.ObjectType.SERVICE_LINK,
            object_id=link.id,
            action=AccountChange.Action.ENDED,
            changes=changes,
            actor_id=command.actor_id,
            reason=command.reason,
        )
    return link.id
