"""Prestadores de uma apólice ou de uma conta, cada um com o custo que vale hoje.

Slice de CONSULTA (só lê). Apólice: a seguradora e os vinculados à apólice. Conta: custodiante
e corretora (a conta não recebe vínculo). Ordem: os da apólice/conta primeiro, depois os
vinculados por nome.
"""

from dataclasses import dataclass
from uuid import UUID

from ninja import Schema

from maud.modules.accounts.queries import fee_in_force, get_account, get_policy, open_links
from maud.modules.accounts.responses import FeeScheduleResponse, fee_response
from maud.modules.entities.api import reference_queryset
from maud.modules.providers.api import (
    BROKER,
    CUSTODIAN,
    INSURER,
    insurer_provider_id,
    provider_names,
    role_label,
)
from maud.shared.clock import get_clock


class ServiceProviderItem(Schema):
    provider_id: UUID | None
    name: str
    role: str
    role_label: str
    link_id: UUID | None
    fee_in_force: FeeScheduleResponse | None


@dataclass(frozen=True)
class ListServiceProvidersQuery:
    policy_id: UUID | None = None
    account_id: UUID | None = None


def execute(query: ListServiceProvidersQuery) -> list[ServiceProviderItem]:
    owner: dict[str, UUID | None] = {"policy_id": query.policy_id, "account_id": query.account_id}
    fixed: list[tuple[UUID | None, str]] = []
    if query.account_id is not None:
        account = get_account(query.account_id)
        fixed.append((account.custodian_id, CUSTODIAN))
        if account.broker_id:
            fixed.append((account.broker_id, BROKER))
        insurer_name = ""
    else:
        assert query.policy_id is not None
        policy = get_policy(query.policy_id)
        fixed.append((insurer_provider_id(policy.insurer_entity_id), INSURER))
        insurer_name = (
            reference_queryset("entity")
            .filter(pk=policy.insurer_entity_id)
            .values_list("display_name", flat=True)
            .first()
            or ""
        )
    links = list(open_links(query.policy_id)) if query.policy_id is not None else []
    names = provider_names([pid for pid, _ in fixed if pid] + [link.provider_id for link in links])
    today = get_clock().now().date()

    def item(provider_id: UUID | None, role: str, link_id: UUID | None) -> ServiceProviderItem:
        fee = fee_in_force(today, **owner, provider_id=provider_id) if provider_id else None
        name = names.get(provider_id, "") if provider_id else ""
        return ServiceProviderItem(
            provider_id=provider_id,
            name=name or ("" if link_id else insurer_name),
            role=role,
            role_label=role_label(role),
            link_id=link_id,
            fee_in_force=fee_response(fee) if fee else None,
        )

    linked = sorted(
        (item(link.provider_id, link.role, link.id) for link in links),
        key=lambda row: (row.name.lower(), row.role),
    )
    return [item(pid, role, None) for pid, role in fixed] + linked
