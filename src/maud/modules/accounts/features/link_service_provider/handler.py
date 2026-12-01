"""Vincular um prestador à apólice ou a uma conta, num papel. Slice de COMANDO (tela, com login).

Seguradora, custodiante e corretora já estão na apólice e na conta; o vínculo é para os demais
(gestora, administradora, outro custodiante...). Cada vinculado pode ter a própria tabela de custo.
Passo a passo:
    1. exatamente uma dona; papel conhecido
    2. conta: não pode estar encerrada
    3. prestador ativo e com o papel; não repete um vínculo aberto nem quem já está na dona
    4. grava o vínculo e a linha de histórico na mesma transação

Erros: 404 policy_not_found, account_not_found
       422 link_owner_required, provider_role_unknown, account_closed, provider_not_found,
           provider_archived, provider_role_missing
       409 service_link_exists
"""

from dataclasses import dataclass
from uuid import UUID

from django.db import transaction

from maud.modules.accounts.domain.account import AccountStatus, check_editable
from maud.modules.accounts.history import as_created, link_snapshot, record_change
from maud.modules.accounts.models import AccountChange, ServiceLink
from maud.modules.accounts.queries import get_account, get_policy, open_links
from maud.modules.accounts.roles import check_provider_role
from maud.modules.providers.api import BROKER, CUSTODIAN, INSURER, ROLES, insurer_provider_id
from maud.shared.clock import get_clock
from maud.shared.errors import ConflictError, DomainError


@dataclass(frozen=True)
class LinkServiceProviderCommand:
    actor_id: int
    provider_id: UUID
    role: str
    policy_id: UUID | None = None
    account_id: UUID | None = None


@dataclass(frozen=True)
class LinkResult:
    id: UUID
    provider_name: str


def execute(command: LinkServiceProviderCommand) -> LinkResult:
    # 1. Dona e papel
    if (command.policy_id is None) == (command.account_id is None):
        raise DomainError(
            "O prestador se vincula à apólice ou a uma conta (uma das duas).",
            code="link_owner_required",
        )
    if command.role not in ROLES:
        raise DomainError(f"Papel desconhecido: {command.role}.", code="provider_role_unknown")

    with transaction.atomic():
        # 2. Dona
        if command.account_id is not None:
            account = get_account(command.account_id, for_update=True)
            check_editable(AccountStatus(account.status))
            policy_id, account_id = account.policy_id, account.id
            already = {CUSTODIAN: account.custodian_id, BROKER: account.broker_id}
        else:
            assert command.policy_id is not None
            policy = get_policy(command.policy_id)
            policy_id, account_id = policy.id, None
            already = {INSURER: insurer_provider_id(policy.insurer_entity_id)}

        # 3. Prestador, papel e repetição
        provider = check_provider_role(command.provider_id, command.role)
        links = open_links(policy_id=policy_id, account_id=account_id)
        if (
            already.get(command.role) == provider.id
            or links.filter(provider_id=provider.id, role=command.role).exists()
        ):
            raise ConflictError(
                f"{provider.name} já está nesse papel aqui.", code="service_link_exists"
            )

        # 4. Grava + histórico
        link = ServiceLink.objects.create(
            policy_id=policy_id,
            account_id=account_id,
            provider_id=provider.id,
            role=command.role,
            created_by_id=command.actor_id,
            created_at=get_clock().now(),
        )
        record_change(
            policy_id=policy_id,
            account_id=account_id,
            object_type=AccountChange.ObjectType.SERVICE_LINK,
            object_id=link.id,
            action=AccountChange.Action.CREATED,
            changes=as_created(link_snapshot(link)),
            actor_id=command.actor_id,
        )
    return LinkResult(id=link.id, provider_name=provider.name)
