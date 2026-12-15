"""Monta a conferência real das entradas antes do futuro motor econômico."""

from dataclasses import dataclass
from datetime import date
from typing import Any, cast
from uuid import UUID

from django.db import models

from maud.modules.accounts.api import (
    cost_payment_account_id,
    cost_rules_on,
    policy_account_options,
)
from maud.modules.assets.api import asset_views, latest_asset_prices, latest_exchange_rates
from maud.modules.positions.domain.business_calendar import business_days, next_business_day
from maud.modules.positions.models import CostPayable, DailyClosing, ProcessingRun
from maud.modules.products.api import paged_policy_options, policy_view
from maud.modules.transactions.api import (
    processing_policy_ids,
    processing_queue_snapshots,
    processing_state,
    ticket_effects_on,
)
from maud.shared.errors import NotFoundError


@dataclass(frozen=True)
class ProcessingEffect:
    stage: str
    ticket_type: str
    asset_name: str
    account_name: str
    situation: str


@dataclass(frozen=True)
class PriceCheck:
    asset_name: str
    reference_date: date | None
    price_type: str
    status: str
    message: str


@dataclass(frozen=True)
class DailyProcessingPreview:
    policy_id: UUID
    processing_date: date | None
    status: str
    effects: tuple[ProcessingEffect, ...]
    prices: tuple[PriceCheck, ...]
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def operation_count(self) -> int:
        return sum(item.stage == "OPERATION" for item in self.effects)

    @property
    def quotation_count(self) -> int:
        return sum(item.stage == "QUOTATION" for item in self.effects)

    @property
    def settlement_count(self) -> int:
        return sum(item.stage == "SETTLEMENT" for item in self.effects)


@dataclass(frozen=True)
class PreviewDailyProcessingQuery:
    policy_id: UUID


@dataclass(frozen=True)
class ProcessingQueueRow:
    policy_id: UUID
    policy_number: str
    product_name: str
    currency: str
    processing_date: date | None
    status: str
    status_label: str
    ticket_count: int
    operation_count: int
    quotation_count: int
    settlement_count: int
    warning_count: int
    blocker_count: int
    last_closed_date: date | None
    pending_days: int
    last_run_status: str
    last_run_error: str


@dataclass(frozen=True)
class DailyProcessingQueue:
    rows: tuple[ProcessingQueueRow, ...]
    number: int
    pages: int
    total: int

    @property
    def has_previous(self) -> bool:
        return self.number > 1

    @property
    def has_next(self) -> bool:
        return self.number < self.pages

    @property
    def has_active_runs(self) -> bool:
        return any(item.last_run_status in {"QUEUED", "RUNNING"} for item in self.rows)


@dataclass(frozen=True)
class ListDailyProcessingQueueQuery:
    search: str = ""
    status: str = ""
    currency: str = ""
    page: int = 1
    page_size: int = 50
    pending_until: date | None = None


def list_queue(query: ListDailyProcessingQueueQuery) -> DailyProcessingQueue:
    """Fila paginada; calcula indicadores somente para a página visível."""
    known_ids = processing_policy_ids()
    include_ids = (
        processing_policy_ids(query.status) if query.status in {"OPEN", "CLOSED"} else None
    )
    exclude_ids = known_ids if query.status == "NOT_STARTED" else frozenset()
    policies = paged_policy_options(
        search=query.search,
        currency=query.currency,
        include_ids=include_ids,
        exclude_ids=exclude_ids,
        page=query.page,
        page_size=query.page_size,
    )
    policy_ids = tuple(item.id for item in policies.items)
    snapshots = processing_queue_snapshots(policy_ids)
    last_closed = {
        item["policy_id"]: item["latest"]
        for item in DailyClosing.objects.filter(policy_id__in=policy_ids)
        .values("policy_id")
        .annotate(latest=models.Max("closing_date"))
    }
    latest_runs: dict[UUID, ProcessingRun] = {}
    for run in ProcessingRun.objects.filter(policy_id__in=policy_ids).order_by(
        "policy_id", "-created_at"
    ):
        latest_runs.setdefault(run.policy_id, run)
    all_asset_ids = (
        set().union(*(snapshots[item].asset_ids for item in policy_ids)) if policy_ids else set()
    )
    assets = asset_views(all_asset_ids)
    price_groups: dict[date, set[UUID]] = {}
    for snapshot in snapshots.values():
        if snapshot.processing_date is None:
            continue
        required = {
            asset_id for asset_id in snapshot.asset_ids if assets[asset_id].family != "CASH"
        }
        price_groups.setdefault(snapshot.processing_date, set()).update(required)
    prices_by_date = {
        processing_date: latest_asset_prices(asset_ids, processing_date)
        for processing_date, asset_ids in price_groups.items()
    }
    labels = {"OPEN": "Aberto", "CLOSED": "Fechado", "NOT_STARTED": "Não iniciado"}
    rows: list[ProcessingQueueRow] = []
    for policy in policies.items:
        snapshot = snapshots[policy.id]
        blockers = 0
        warnings = 0
        if snapshot.processing_date is not None:
            prices = prices_by_date.get(snapshot.processing_date, {})
            for asset_id in snapshot.asset_ids:
                if assets[asset_id].family == "CASH":
                    continue
                price = prices.get(asset_id)
                if price is None or (
                    asset_id in snapshot.exact_price_asset_ids
                    and price.price_date != snapshot.processing_date
                ):
                    blockers += 1
                elif price.price_date < snapshot.processing_date:
                    warnings += 1
        rows.append(
            ProcessingQueueRow(
                policy_id=policy.id,
                policy_number=policy.policy_number,
                product_name=policy.product_name,
                currency=policy.currency,
                processing_date=snapshot.processing_date,
                status=snapshot.status,
                status_label=labels[snapshot.status],
                ticket_count=snapshot.ticket_count,
                operation_count=snapshot.operation_count,
                quotation_count=snapshot.quotation_count,
                settlement_count=snapshot.settlement_count,
                warning_count=warnings,
                blocker_count=blockers,
                last_closed_date=last_closed.get(policy.id),
                pending_days=(
                    len(business_days(snapshot.processing_date, query.pending_until))
                    if snapshot.processing_date
                    and query.pending_until
                    and query.pending_until >= snapshot.processing_date
                    else 0
                ),
                last_run_status=(latest_runs[policy.id].status if policy.id in latest_runs else ""),
                last_run_error=(
                    latest_runs[policy.id].error_message if policy.id in latest_runs else ""
                ),
            )
        )
    rows.sort(
        key=lambda row: (
            0 if row.blocker_count else 1,
            0 if row.status == "OPEN" else 1,
            row.processing_date or date.max,
            row.policy_number,
        )
    )
    return DailyProcessingQueue(tuple(rows), policies.number, policies.pages, policies.total)


def execute(query: PreviewDailyProcessingQuery) -> DailyProcessingPreview:
    policy = policy_view(query.policy_id)
    if policy is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")
    state = processing_state(query.policy_id)
    if state is None:
        return DailyProcessingPreview(query.policy_id, None, "NOT_STARTED", (), (), (), ())

    raw_effects = cast(
        tuple[dict[str, Any], ...], ticket_effects_on(query.policy_id, state.processing_date)
    )
    effect_asset_ids = {leg["asset_id"] for ticket in raw_effects for leg in ticket["legs"]}
    previous = (
        DailyClosing.objects.filter(
            policy_id=query.policy_id, closing_date__lt=state.processing_date
        )
        .order_by("-closing_date")
        .first()
    )
    position_asset_ids = (
        set(previous.positions.values_list("asset_id", flat=True)) if previous else set()
    )
    asset_ids = effect_asset_ids | position_asset_ids
    assets = asset_views(asset_ids)
    accounts = {item.id: item.external_id for item in policy_account_options(query.policy_id)}
    prices = latest_asset_prices(
        {asset_id for asset_id in asset_ids if assets[asset_id].family != "CASH"},
        state.processing_date,
    )
    effects: list[ProcessingEffect] = []
    exact_price_assets: set[UUID] = set()
    for ticket in raw_effects:
        stages = ticket["effects"]
        for stage in stages:
            for leg in ticket["legs"]:
                asset_id = leg["asset_id"]
                asset = assets[asset_id]
                if stage == "QUOTATION" and asset.family != "CASH":
                    exact_price_assets.add(asset_id)
                effects.append(
                    ProcessingEffect(
                        stage=str(stage),
                        ticket_type=str(ticket["transaction_type"]),
                        asset_name=asset.short_name,
                        account_name=accounts.get(leg["account_id"], str(leg["account_id"])),
                        situation="Pronto"
                        if leg["quantity"] is not None
                        else "Calculado no processamento",
                    )
                )

    blockers: list[str] = []
    warnings: list[str] = []
    price_checks: list[PriceCheck] = []
    for asset_id in sorted(
        (item for item in asset_ids if assets[item].family != "CASH"),
        key=lambda item: assets[item].short_name,
    ):
        asset = assets[asset_id]
        price = prices.get(asset_id)
        if price is None:
            message = f"{asset.short_name}: nenhum preço positivo encontrado."
            blockers.append(message)
            price_checks.append(PriceCheck(asset.short_name, None, "", "BLOCKER", message))
            continue
        if asset_id in exact_price_assets and price.price_date != state.processing_date:
            message = f"{asset.short_name}: a cotização exige preço na data exata."
            blockers.append(message)
            price_checks.append(
                PriceCheck(asset.short_name, price.price_date, price.price_type, "BLOCKER", message)
            )
            continue
        age = (state.processing_date - price.price_date).days
        if age > 0:
            message = f"{asset.short_name}: usando preço de {price.price_date:%d/%m/%Y}."
            warnings.append(message)
            price_checks.append(
                PriceCheck(asset.short_name, price.price_date, price.price_type, "WARNING", message)
            )
        else:
            price_checks.append(
                PriceCheck(
                    asset.short_name,
                    price.price_date,
                    price.price_type,
                    "READY",
                    "Preço disponível",
                )
            )
    exchange_pairs: set[tuple[str, str]] = set()
    for asset_id in asset_ids:
        asset = assets[asset_id]
        if asset.family == "CASH":
            if asset.currency != policy.currency:
                exchange_pairs.add((asset.currency, policy.currency))
            continue
        price = prices.get(asset_id)
        if price is not None and price.currency != policy.currency:
            exchange_pairs.add((price.currency, policy.currency))
    if previous is not None:
        exchange_pairs.update(
            (currency, policy.currency)
            for currency in previous.obligations.values_list("currency", flat=True)
            if currency != policy.currency
        )
    cost_currencies = {
        rule.currency
        for rule in cost_rules_on(query.policy_id, state.processing_date)
        if (rule.variable_rate_pct or 0) > 0
        or (rule.minimum_amount or 0) > 0
        or (rule.fixed_amount or 0) > 0
    }
    cost_currencies.update(
        CostPayable.objects.filter(policy_id=query.policy_id, paid_at__isnull=True).values_list(
            "currency", flat=True
        )
    )
    for currency in cost_currencies:
        if currency != policy.currency:
            exchange_pairs.add((policy.currency, currency))
            exchange_pairs.add((currency, policy.currency))
    exchange_rates = latest_exchange_rates(exchange_pairs, state.processing_date)
    for source, target in sorted(exchange_pairs):
        label = f"Câmbio {source}/{target}"
        rate = exchange_rates.get((source, target))
        if rate is None:
            message = f"Falta taxa de câmbio de {source} para {target}."
            blockers.append(message)
            price_checks.append(PriceCheck(label, None, "", "BLOCKER", message))
        elif rate.price_date < state.processing_date:
            message = f"{label}: usando taxa de {rate.price_date:%d/%m/%Y}."
            warnings.append(message)
            price_checks.append(
                PriceCheck(label, rate.price_date, rate.price_type, "WARNING", message)
            )
        else:
            price_checks.append(
                PriceCheck(label, rate.price_date, rate.price_type, "READY", "Taxa disponível")
            )
    if next_business_day(state.processing_date).month != state.processing_date.month:
        for currency in sorted(cost_currencies):
            if cost_payment_account_id(query.policy_id, currency) is None:
                blockers.append(f"Configure a conta pagadora de custos em {currency}.")
    return DailyProcessingPreview(
        query.policy_id,
        state.processing_date,
        state.status,
        tuple(effects),
        tuple(price_checks),
        tuple(blockers),
        tuple(warnings),
    )
