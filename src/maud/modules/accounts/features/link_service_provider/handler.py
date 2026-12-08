"""Vincular um prestador à apólice num papel. Slice de COMANDO (tela e API).

Seguradora, custodiante e corretora são campos da apólice e da conta; o vínculo
(`PolicyProvider`) é para securitizadora, gestora de recursos, estruturadora (uma de cada por
apólice) e administradora (ADR 0014, `domain/placement.py`). A conta não recebe vínculo.
Cada vinculado pode ter a própria tabela de custo.
Passo a passo:
    1. papel conhecido e que vai para a apólice
    2. prestador ativo e com o papel; não repete um vínculo aberto nem a seguradora da apólice
    3. o papel ainda não tem prestador na apólice
    4. grava o vínculo e a linha de histórico na mesma transação

Erros: 404 policy_not_found
       422 provider_role_unknown, provider_role_wrong_place, provider_not_found,
           provider_archived, provider_role_missing
       409 service_link_exists, service_link_role_taken
"""

from dataclasses import dataclass
from uuid import UUID

from django.db import transaction

from maud.modules.accounts.domain.placement import check_link_place
from maud.modules.accounts.history import as_created, link_snapshot, record_change
from maud.modules.accounts.models import AccountChange, PolicyProvider
from maud.modules.accounts.queries import get_policy, open_links
from maud.modules.accounts.roles import check_provider_role
from maud.modules.providers.api import ROLES, insurer_provider_id, role_label
from maud.shared.clock import get_clock
from maud.shared.errors import ConflictError, DomainError


@dataclass(frozen=True)
class LinkServiceProviderCommand:
    actor_id: int
    provider_id: UUID
    role: str
    policy_id: UUID


@dataclass(frozen=True)
class LinkResult:
    id: UUID
    provider_name: str


def execute(command: LinkServiceProviderCommand) -> LinkResult:
    # 1. Papel conhecido e do lugar certo
    if command.role not in ROLES:
        raise DomainError(f"Papel desconhecido: {command.role}.", code="provider_role_unknown")
    check_link_place(command.role)

    with transaction.atomic():
        # 2. Prestador, papel e repetição
        policy = get_policy(command.policy_id)
        provider = check_provider_role(command.provider_id, command.role)
        links = open_links(policy.id)
        if (
            insurer_provider_id(policy.insurer_entity_id) == provider.id
            or links.filter(provider_id=provider.id, role=command.role).exists()
        ):
            raise ConflictError(
                f"{provider.name} já está nesse papel aqui.", code="service_link_exists"
            )

        # 3. Uma vaga por papel
        if links.filter(role=command.role).exists():
            raise ConflictError(
                f"A apólice já tem {role_label(command.role).lower()}. Use Alterar para trocar.",
                code="service_link_role_taken",
            )

        # 4. Grava + histórico
        link = PolicyProvider.objects.create(
            policy_id=policy.id,
            provider_id=provider.id,
            role=command.role,
            created_by_id=command.actor_id,
            created_at=get_clock().now(),
        )
        record_change(
            policy_id=policy.id,
            account_id=None,
            object_type=AccountChange.ObjectType.SERVICE_LINK,
            object_id=link.id,
            action=AccountChange.Action.CREATED,
            changes=as_created(link_snapshot(link)),
            actor_id=command.actor_id,
        )
    return LinkResult(id=link.id, provider_name=provider.name)
