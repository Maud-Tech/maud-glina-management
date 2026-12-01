"""Números do painel operacional. Slice de CONSULTA (só lê).

Junta o que se sabe hoje das apólices: quantidades (produtos, apólices, contas), operações,
pendências, metas de retorno do regulamento e custo contratado (taxas e valores em vigor de
todos os prestadores da apólice e das contas ativas).

Escala: número fixo de consultas, seja 1 ou 10 mil apólices (todas as leituras são em lote;
o teste trava isso). Filtros: moeda, situação, seguradora e custodiante; sem filtro, o cartão
de produtos conta todos os produtos (inclusive os que ainda não têm apólice).
Retorno e patrimônio dependem de fechamento conferido, que ainda não existe: `has_closing` vem
falso e a tela mostra o estado vazio (nada de estimativa, ADR 0008).
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from statistics import median
from uuid import UUID

from maud.modules.accounts.domain.account import AccountStatus
from maud.modules.accounts.features.list_policies.handler import PolicyItem, items_for
from maud.modules.accounts.models import PolicyAccount
from maud.modules.accounts.queries import fees_in_force_bulk, open_links_bulk
from maud.modules.products.api import (
    POLICY_ACTIVE,
    PolicyOverview,
    policy_overviews,
    product_status_counts,
)
from maud.modules.providers.api import (
    BROKER,
    CUSTODIAN,
    INSURER,
    provider_ids_by_entity,
    provider_names,
)
from maud.shared.clock import get_clock

MONTHS_IN = {"MONTHLY": 1, "QUARTERLY": 3, "ANNUAL": 12}
CENTS = Decimal("0.01")
SITUATIONS = ("accepting", "blocked", "pending")


@dataclass(frozen=True)
class PanelFilters:
    currency: str | None = None
    situation: str | None = None  # accepting | blocked | pending
    insurer_entity_id: UUID | None = None
    custodian_id: UUID | None = None

    @property
    def active(self) -> bool:
        return any((self.currency, self.situation, self.insurer_entity_id, self.custodian_id))


@dataclass(frozen=True)
class Option:
    value: str
    label: str


@dataclass(frozen=True)
class CostShare:
    role: str
    rate_pct: Decimal


@dataclass(frozen=True)
class MonthlyCost:
    currency: str
    minimums: Decimal
    fixed: Decimal


@dataclass(frozen=True)
class TargetRange:
    benchmark: str
    lowest_spread_pct: Decimal
    highest_spread_pct: Decimal
    products: int


@dataclass(frozen=True)
class PanelPolicy:
    policy_id: UUID
    product_id: UUID
    policy_number: str
    product_code: str
    product_name: str
    currency: str
    effective_until: date | None
    accepts_operations: bool
    operation_blockers: tuple[str, ...]
    pendencies: tuple[str, ...]
    cost_rate_pct: Decimal | None
    target_benchmark: str | None
    target_spread_pct: Decimal | None


@dataclass(frozen=True)
class OperationsPanel:
    as_of: date
    filters: PanelFilters
    products_by_status: dict[str, int]
    active_policies: int
    accepting: int
    next_expiry: date | None
    accounts_by_status: dict[str, int]
    active_custodians: int
    pendencies: int
    policies_with_pendencies: int
    pendencies_by_code: dict[str, int]
    policies: tuple[PanelPolicy, ...]  # todas as ativas do recorte, das mais urgentes às menos
    targets: tuple[TargetRange, ...]
    without_target: int
    median_cost_pct: Decimal | None
    lowest_cost_pct: Decimal | None
    highest_cost_pct: Decimal | None
    cost_by_role: tuple[CostShare, ...]
    policies_with_cost: int
    monthly_costs: tuple[MonthlyCost, ...]
    currencies: tuple[Option, ...] = field(default_factory=tuple)
    insurers: tuple[Option, ...] = field(default_factory=tuple)
    custodians: tuple[Option, ...] = field(default_factory=tuple)
    has_closing: bool = False


@dataclass(frozen=True)
class _Account:
    id: UUID
    policy_id: UUID
    status: str
    custodian_id: UUID
    broker_id: UUID | None


@dataclass
class _Costs:
    rates: dict[UUID, dict[str, Decimal]]  # apólice -> papel -> % a.a.
    minimums: dict[str, Decimal]
    fixed: dict[str, Decimal]


def _costs(today: date, policies: list[PolicyOverview], accounts: list[_Account]) -> _Costs:
    """Custos em vigor dos prestadores atuais de cada apólice e das contas ativas dela."""
    policy_ids = [policy.id for policy in policies]
    active_accounts = {
        account.id: account for account in accounts if account.status == AccountStatus.ACTIVE.value
    }
    insurers = provider_ids_by_entity(list({policy.insurer_entity_id for policy in policies}))
    payer_role: dict[tuple[UUID | None, UUID | None, UUID], str] = {}
    for policy in policies:
        insurer = insurers.get(policy.insurer_entity_id)
        if insurer:
            payer_role[(policy.id, None, insurer)] = INSURER
    for account in active_accounts.values():
        payer_role[(None, account.id, account.custodian_id)] = CUSTODIAN
        if account.broker_id:
            payer_role[(None, account.id, account.broker_id)] = BROKER
    for link in open_links_bulk(policy_ids=policy_ids, account_ids=list(active_accounts)):
        owner = (None, link.account_id) if link.account_id else (link.policy_id, None)
        payer_role.setdefault((*owner, link.provider_id), link.role)

    rates: dict[UUID, dict[str, Decimal]] = {}
    minimums: dict[str, Decimal] = {}
    fixed: dict[str, Decimal] = {}
    for fee in fees_in_force_bulk(today, policy_ids=policy_ids, account_ids=list(active_accounts)):
        role = payer_role.get((fee.policy_id, fee.account_id, fee.provider_id))
        if role is None:  # prestador que não está mais ligado: o custo antigo não conta
            continue
        if fee.policy_id is not None:
            policy_id = fee.policy_id
        else:
            assert fee.account_id is not None
            policy_id = active_accounts[fee.account_id].policy_id
        if fee.variable_rate_pct is not None:
            by_role = rates.setdefault(policy_id, {})
            by_role[role] = by_role.get(role, Decimal(0)) + fee.variable_rate_pct
        if fee.minimum_amount is not None:
            minimums[fee.currency_id] = minimums.get(fee.currency_id, Decimal(0)) + (
                fee.minimum_amount
            )
        if fee.fixed_amount is not None:
            per_month = fee.fixed_amount / MONTHS_IN.get(fee.fixed_period, 1)
            fixed[fee.currency_id] = fixed.get(fee.currency_id, Decimal(0)) + per_month
    return _Costs(rates=rates, minimums=minimums, fixed=fixed)


def _situation(item: PolicyItem, situation: str) -> bool:
    if situation == "accepting":
        return item.accepts_operations
    if situation == "blocked":
        return not item.accepts_operations
    return bool(item.pendencies)


def _attention_key(policy: PanelPolicy) -> tuple[int, int, date]:
    """Bloqueadas primeiro, depois as com mais pendências, depois as que vencem antes."""
    return (
        0 if not policy.accepts_operations else 1,
        -len(policy.pendencies),
        policy.effective_until or date.max,
    )


def execute(filters: PanelFilters | None = None) -> OperationsPanel:
    filters = filters or PanelFilters()
    today = get_clock().now().date()
    everything = policy_overviews()
    accounts = [
        _Account(*row)
        for row in PolicyAccount.objects.filter(
            policy_id__in=[o.id for o in everything]
        ).values_list("id", "policy_id", "status", "custodian_id", "broker_id")
    ]

    # Opções dos filtros: o que existe na carteira
    custodian_ids = list({account.custodian_id for account in accounts})
    custodian_names = provider_names(custodian_ids)
    currencies = tuple(Option(code, code) for code in sorted({o.currency for o in everything}))
    insurers = tuple(
        sorted(
            {Option(str(o.insurer_entity_id), o.insurer_name) for o in everything},
            key=lambda option: option.label.lower(),
        )
    )
    custodians = tuple(
        sorted(
            (Option(str(pid), custodian_names.get(pid, "")) for pid in custodian_ids),
            key=lambda option: option.label.lower(),
        )
    )

    # Recorte: moeda, seguradora e custodiante valem para tudo; situação, para as ativas
    scoped = [
        o
        for o in everything
        if (filters.currency is None or o.currency == filters.currency)
        and (filters.insurer_entity_id is None or o.insurer_entity_id == filters.insurer_entity_id)
    ]
    if filters.custodian_id is not None:
        with_custodian = {
            account.policy_id
            for account in accounts
            if account.custodian_id == filters.custodian_id
        }
        scoped = [o for o in scoped if o.id in with_custodian]
    active_overviews = [o for o in scoped if o.status == POLICY_ACTIVE]
    active = items_for(active_overviews)
    if filters.situation in SITUATIONS:
        active = [item for item in active if _situation(item, filters.situation)]
        kept = {item.id for item in active}
        active_overviews = [o for o in active_overviews if o.id in kept]
        scoped = active_overviews
    scoped_ids = {o.id for o in scoped}
    scoped_accounts = [account for account in accounts if account.policy_id in scoped_ids]

    costs = _costs(today, active_overviews, scoped_accounts)
    targets = {
        o.id: (o.target_return_benchmark, o.target_return_spread_pct) for o in active_overviews
    }
    rows = [
        PanelPolicy(
            policy_id=item.id,
            product_id=item.product.id,
            policy_number=item.policy_number,
            product_code=item.product.code,
            product_name=item.product.name,
            currency=item.currency,
            effective_until=item.effective_until,
            accepts_operations=item.accepts_operations,
            operation_blockers=tuple(item.operation_blockers),
            pendencies=tuple(pendency.message for pendency in item.pendencies),
            cost_rate_pct=sum(costs.rates[item.id].values(), Decimal(0))
            if item.id in costs.rates
            else None,
            target_benchmark=targets[item.id][0],
            target_spread_pct=targets[item.id][1],
        )
        for item in active
    ]

    # Metas do regulamento: faixa de spread por referência, sem listar produto a produto
    spreads: dict[str, list[Decimal]] = {}
    without_target = 0
    for overview in active_overviews:
        if overview.target_return_benchmark is None:
            without_target += 1
        else:
            spreads.setdefault(overview.target_return_benchmark, []).append(
                overview.target_return_spread_pct or Decimal(0)
            )

    # Custo: mediana e faixa (média simples engana com muitas apólices); composição média
    totals = [sum(by_role.values(), Decimal(0)) for by_role in costs.rates.values()]
    role_totals: dict[str, Decimal] = {}
    for by_role in costs.rates.values():
        for role, value in by_role.items():
            role_totals[role] = role_totals.get(role, Decimal(0)) + value
    with_cost = len(costs.rates)

    pendency_codes = Counter(p.code for item in active for p in item.pendencies)
    expiries = [item.effective_until for item in active if item.effective_until]
    products_by_status = (
        dict(Counter(o.product_status for o in {o.product_id: o for o in scoped}.values()))
        if filters.active
        else product_status_counts()
    )
    return OperationsPanel(
        as_of=today,
        filters=filters,
        products_by_status=products_by_status,
        active_policies=len(active),
        accepting=sum(1 for item in active if item.accepts_operations),
        next_expiry=min(expiries) if expiries else None,
        accounts_by_status=dict(Counter(account.status for account in scoped_accounts)),
        active_custodians=len(
            {
                account.custodian_id
                for account in scoped_accounts
                if account.status == AccountStatus.ACTIVE.value
            }
        ),
        pendencies=sum(pendency_codes.values()),
        policies_with_pendencies=sum(1 for item in active if item.pendencies),
        pendencies_by_code=dict(pendency_codes.most_common()),
        policies=tuple(sorted(rows, key=_attention_key)),
        targets=tuple(
            TargetRange(
                benchmark=benchmark,
                lowest_spread_pct=min(values),
                highest_spread_pct=max(values),
                products=len(values),
            )
            for benchmark, values in sorted(spreads.items())
        ),
        without_target=without_target,
        median_cost_pct=Decimal(median(totals)) if totals else None,
        lowest_cost_pct=min(totals) if totals else None,
        highest_cost_pct=max(totals) if totals else None,
        cost_by_role=tuple(
            CostShare(role=role, rate_pct=value / with_cost)
            for role, value in sorted(role_totals.items(), key=lambda pair: -pair[1])
        ),
        policies_with_cost=with_cost,
        monthly_costs=tuple(
            MonthlyCost(
                currency=currency,
                minimums=costs.minimums.get(currency, Decimal(0)).quantize(CENTS),
                fixed=costs.fixed.get(currency, Decimal(0)).quantize(CENTS),
            )
            for currency in sorted({*costs.minimums, *costs.fixed})
        ),
        currencies=currencies,
        insurers=insurers,
        custodians=custodians,
    )
