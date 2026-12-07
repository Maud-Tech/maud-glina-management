"""Apólices com produto, moeda, situação e pendências cadastrais. Slice de CONSULTA (só lê).

Serve a API de leitura interna (`endpoint.py`). Junta o que o products sabe (apólice, produto,
se aceita operações) com o que este módulo sabe (contas, custo da seguradora) e diz o que falta
no cadastro (`domain/pendencies.py`). Não altera nada.
"""

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from django.db.models import Count, Max, Q
from ninja import Schema

from maud.modules.accounts.domain.account import AccountStatus
from maud.modules.accounts.domain.pendencies import (
    PENDENCY_TEXT,
    PolicyRegistration,
    registration_pendencies,
)
from maud.modules.accounts.models import AccountChange, PolicyAccount
from maud.modules.accounts.queries import fees_in_force_bulk
from maud.modules.products.api import POLICY_EXPIRED, PolicyOverview, policy_overviews
from maud.modules.providers.api import provider_ids_by_entity


class InsurerItem(Schema):
    entity_id: UUID
    name: str


class ProductItem(Schema):
    id: UUID
    code: str
    name: str
    status: str


class PendencyItem(Schema):
    code: str
    message: str


class PolicyItem(Schema):
    id: UUID
    policy_number: str
    status: str
    issue_date: date | None
    effective_from: date
    effective_until: date | None
    currency: str
    insurer: InsurerItem
    product: ProductItem
    mandate_version: int | None
    accepts_operations: bool
    operation_blockers: list[str]
    pendencies: list[PendencyItem]
    active_accounts: int
    as_of: date
    updated_at: datetime


@dataclass(frozen=True)
class ListPoliciesQuery:
    status: str | None = None
    policy_id: UUID | None = None


def execute(query: ListPoliciesQuery) -> list[PolicyItem]:
    return items_for(policy_overviews(policy_id=query.policy_id, status=query.status))


def items_for(overviews: list[PolicyOverview]) -> list[PolicyItem]:
    """Monta as apólices com um número fixo de consultas, seja 1 ou 10 mil (também usado pelo
    painel, que já tem as apólices na mão)."""
    if not overviews:
        return []
    ids = [overview.id for overview in overviews]
    accounts: dict[UUID, dict[str, int]] = {
        row["policy_id"]: {"active": row["active"], "draft": row["draft"]}
        for row in PolicyAccount.objects.filter(policy_id__in=ids)
        .values("policy_id")
        .annotate(
            active=Count("id", filter=Q(status=AccountStatus.ACTIVE.value)),
            draft=Count("id", filter=Q(status=AccountStatus.DRAFT.value)),
        )
    }
    last_change = dict(
        AccountChange.objects.filter(policy_id__in=ids)
        .values("policy_id")
        .annotate(last=Max("changed_at"))
        .values_list("policy_id", "last")
    )
    insurers = provider_ids_by_entity(list({o.insurer_entity_id for o in overviews}))
    charged = {
        (fee.policy_id, fee.provider_id)
        for fee in fees_in_force_bulk(overviews[0].as_of, policy_ids=ids, account_ids=[])
    }
    return [
        item(
            overview,
            accounts.get(overview.id, {}),
            last_change.get(overview.id),
            has_insurer_fee=(overview.id, insurers.get(overview.insurer_entity_id)) in charged,
        )
        for overview in overviews
    ]


def item(
    overview: PolicyOverview,
    accounts: dict[str, int],
    last_change: datetime | None,
    *,
    has_insurer_fee: bool,
) -> PolicyItem:
    active = accounts.get("active", 0)
    pendencies = registration_pendencies(
        PolicyRegistration(
            expired=overview.status == POLICY_EXPIRED,
            effective_until=overview.effective_until,
            has_policy_contract=overview.has_policy_contract,
            has_mandate_in_force=overview.mandate_version is not None,
            has_insurer_fee=has_insurer_fee,
            active_accounts=active,
            draft_accounts=accounts.get("draft", 0),
        ),
        overview.as_of,
    )
    return PolicyItem(
        id=overview.id,
        policy_number=overview.policy_number,
        status=overview.status,
        issue_date=overview.issue_date,
        effective_from=overview.effective_from,
        effective_until=overview.effective_until,
        currency=overview.currency,
        insurer=InsurerItem(entity_id=overview.insurer_entity_id, name=overview.insurer_name),
        product=ProductItem(
            id=overview.product_id,
            code=overview.product_code,
            name=overview.product_name,
            status=overview.product_status,
        ),
        mandate_version=overview.mandate_version,
        accepts_operations=overview.accepts_operations,
        operation_blockers=list(overview.operation_blockers),
        pendencies=[PendencyItem(code=p.value, message=PENDENCY_TEXT[p]) for p in pendencies],
        active_accounts=active,
        as_of=overview.as_of,
        updated_at=max(overview.updated_at, last_change) if last_change else overview.updated_at,
    )
