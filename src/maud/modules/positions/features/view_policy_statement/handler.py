"""Extrato dos efeitos econômicos que já possuem fechamento corrente."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from maud.modules.accounts.api import policy_account_options
from maud.modules.assets.api import asset_views
from maud.modules.positions.models import (
    AssetEventEffect,
    CostPayable,
    DailyClosing,
    DailyCostAccrual,
)
from maud.modules.products.api import policy_view
from maud.modules.providers.api import provider_names
from maud.modules.transactions.api import ticket_effects_between
from maud.shared.errors import DomainError, NotFoundError


@dataclass(frozen=True)
class PolicyStatementQuery:
    policy_id: UUID
    start_date: date
    end_date: date
    account_id: UUID | None = None
    transaction_type: str = ""


@dataclass(frozen=True)
class StatementRow:
    ticket_id: UUID
    effect_date: date
    stage: str
    transaction_type: str
    operation_date: date
    quotation_date: date | None
    settlement_date: date
    account_id: UUID | None
    account_name: str
    custodian_name: str
    asset_name: str
    asset_family: str
    currency: str
    quantity: Decimal | None
    policy_share_quantity: Decimal | None
    financial_amount: Decimal | None


@dataclass(frozen=True)
class PolicyStatement:
    policy_id: UUID
    currency: str
    requested_start_date: date
    requested_end_date: date
    opening_date: date | None
    effective_end_date: date | None
    initial_net_asset_value: Decimal | None
    final_net_asset_value: Decimal | None
    contributions: Decimal
    redemptions: Decimal
    rows: tuple[StatementRow, ...]


def _applicable_legs(
    ticket_type: str,
    stage: str,
    legs: tuple[dict[str, Any], ...],
    assets: dict[UUID, Any],
) -> list[dict[str, Any]]:
    cash = [leg for leg in legs if assets[leg["asset_id"]].family == "CASH"]
    noncash = [leg for leg in legs if assets[leg["asset_id"]].family != "CASH"]
    fund = any(assets[leg["asset_id"]].is_open_ended_fund for leg in noncash)
    if ticket_type == "TRANSFER" and stage == "OPERATION":
        return list(legs)
    if ticket_type in {"CONTRIBUTION", "REDEMPTION"} and stage == "SETTLEMENT":
        return cash
    if ticket_type == "COST_PAYMENT" and stage == "SETTLEMENT":
        return cash
    if ticket_type in {"BUY", "SELL"} and (
        (not fund and stage == "OPERATION") or (fund and stage == "QUOTATION")
    ):
        return noncash
    if ticket_type in {"BUY", "SELL"} and stage == "SETTLEMENT":
        return cash
    return []


def execute(query: PolicyStatementQuery) -> PolicyStatement:
    if query.start_date > query.end_date:
        raise DomainError("A data inicial não pode superar a final.", code="period_invalid")
    policy = policy_view(query.policy_id)
    if policy is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")
    opening = (
        DailyClosing.objects.filter(policy_id=query.policy_id, closing_date__lt=query.start_date)
        .order_by("-closing_date")
        .first()
    )
    final = (
        DailyClosing.objects.filter(policy_id=query.policy_id, closing_date__lte=query.end_date)
        .order_by("-closing_date")
        .first()
    )
    closed_dates = frozenset(
        DailyClosing.objects.filter(
            policy_id=query.policy_id,
            closing_date__range=(query.start_date, query.end_date),
        ).values_list("closing_date", flat=True)
    )
    effects = cast(
        tuple[dict[str, Any], ...],
        ticket_effects_between(query.policy_id, query.start_date, query.end_date),
    )
    asset_ids = {
        cast(UUID, leg["asset_id"])
        for effect in effects
        for leg in cast(tuple[dict[str, Any], ...], effect["legs"])
    }
    event_effects = list(
        AssetEventEffect.objects.filter(
            closing__policy_id=query.policy_id,
            effect_date__range=(query.start_date, query.end_date),
        )
        .select_related("event")
        .order_by("effect_date", "stage", "event_id", "account_id")
    )
    asset_ids.update(item.asset_id for item in event_effects)
    assets = asset_views(asset_ids)
    accounts = {item.id: item for item in policy_account_options(query.policy_id)}
    payment_names = {
        item.payment_ticket_id: item
        for item in CostPayable.objects.filter(policy_id=query.policy_id).exclude(
            payment_ticket_id=None
        )
    }
    payment_providers = provider_names([item.provider_id for item in payment_names.values()])
    rows: list[StatementRow] = []
    contributions = Decimal("0")
    redemptions = Decimal("0")
    for effect in effects:
        effect_date = cast(date, effect["effect_date"])
        if effect_date not in closed_dates:
            continue
        ticket_type = str(effect["transaction_type"])
        if query.transaction_type and ticket_type != query.transaction_type:
            continue
        stage = str(effect["stage"])
        legs = cast(tuple[dict[str, Any], ...], effect["legs"])
        for leg in _applicable_legs(ticket_type, stage, legs, assets):
            account_id = cast(UUID, leg["account_id"])
            if query.account_id and account_id != query.account_id:
                continue
            asset = assets[cast(UUID, leg["asset_id"])]
            quantity = cast(Decimal | None, leg["quantity"])
            financial = cast(Decimal | None, leg["financial_amount"])
            if asset.family == "CASH":
                financial = quantity
            elif financial is None and quantity is not None and leg["unit_price"] is not None:
                financial = abs(quantity * cast(Decimal, leg["unit_price"]))
            shares = cast(Decimal | None, effect["policy_share_quantity"])
            if shares is not None and ticket_type == "REDEMPTION":
                shares = -shares
            if stage == "SETTLEMENT" and ticket_type == "CONTRIBUTION" and financial:
                contributions += abs(financial)
            if stage == "SETTLEMENT" and ticket_type == "REDEMPTION" and financial:
                redemptions += abs(financial)
            account = accounts[account_id]
            payment = payment_names.get(cast(UUID, effect["ticket_id"]))
            asset_name = asset.name
            if payment is not None:
                asset_name = (
                    f"{payment_providers.get(payment.provider_id, 'Prestador')} · "
                    f"{payment.competence_start:%m/%Y}"
                )
            rows.append(
                StatementRow(
                    cast(UUID, effect["ticket_id"]),
                    effect_date,
                    stage,
                    ticket_type,
                    cast(date, effect["operation_date"]),
                    cast(date | None, effect["quotation_date"]),
                    cast(date, effect["settlement_date"]),
                    account_id,
                    account.external_id,
                    account.custodian_name,
                    asset_name,
                    asset.family,
                    asset.currency,
                    quantity,
                    shares if ticket_type in {"CONTRIBUTION", "REDEMPTION"} else None,
                    financial,
                )
            )
    for event_effect in event_effects:
        if query.transaction_type and query.transaction_type != "ASSET_EVENT":
            continue
        if query.account_id and event_effect.account_id != query.account_id:
            continue
        account = accounts[event_effect.account_id]
        asset = assets[event_effect.asset_id]
        _, expected, effective = (
            event_effect.event.recognition_date,
            event_effect.event.expected_settlement_date,
            event_effect.event.effective_settlement_date,
        )
        rows.append(
            StatementRow(
                event_effect.event_id,
                event_effect.effect_date,
                event_effect.stage,
                "ASSET_EVENT",
                event_effect.event.event_date,
                event_effect.event.recognition_date,
                effective or expected or event_effect.effect_date,
                event_effect.account_id,
                account.external_id,
                account.custodian_name,
                f"{event_effect.event.get_event_type_display()} · {asset.name}",
                asset.family,
                event_effect.currency,
                event_effect.eligible_quantity,
                None,
                event_effect.amount,
            )
        )
    cost_accruals = list(
        DailyCostAccrual.objects.filter(
            policy_id=query.policy_id,
            reference_date__range=(query.start_date, query.end_date),
        ).order_by("reference_date", "provider_id")
    )
    names = provider_names(list({item.provider_id for item in cost_accruals}))
    for accrual in cost_accruals:
        if query.transaction_type and query.transaction_type != "COST":
            continue
        if query.account_id and accrual.account_id != query.account_id:
            continue
        cost_account = accounts.get(accrual.account_id) if accrual.account_id else None
        rows.append(
            StatementRow(
                accrual.id,
                accrual.reference_date,
                "ACCRUAL",
                "COST",
                accrual.reference_date,
                None,
                accrual.reference_date,
                accrual.account_id,
                cost_account.external_id if cost_account else "Apólice",
                cost_account.custodian_name if cost_account else "Consolidado",
                names.get(accrual.provider_id, "Custo do prestador"),
                "COST",
                accrual.currency,
                None,
                None,
                -accrual.accrued_amount,
            )
        )
    stage_order = {
        "OPERATION": 0,
        "QUOTATION": 1,
        "RECOGNITION": 2,
        "SETTLEMENT": 3,
        "ACCRUAL": 4,
    }
    rows.sort(
        key=lambda row: (
            row.effect_date,
            stage_order[row.stage],
            str(row.ticket_id),
            row.asset_name,
        )
    )
    return PolicyStatement(
        query.policy_id,
        policy.currency,
        query.start_date,
        query.end_date,
        opening.closing_date if opening else None,
        final.closing_date if final else None,
        opening.net_asset_value if opening else None,
        final.net_asset_value if final else None,
        contributions,
        redemptions,
        tuple(rows),
    )
