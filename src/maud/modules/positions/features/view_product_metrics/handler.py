"""Consulta patrimônio, cotas e retorno pela série corrente de fechamentos."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from maud.modules.positions.models import DailyClosing
from maud.modules.products.api import policy_view
from maud.modules.transactions.api import ticket_effects_between
from maud.shared.errors import DomainError, NotFoundError

INITIAL_UNIT_PRICE = Decimal("100")


@dataclass(frozen=True)
class ProductMetricsQuery:
    policy_id: UUID
    start_date: date
    end_date: date


@dataclass(frozen=True)
class DailyMetric:
    closing_date: date
    net_asset_value: Decimal
    share_quantity: Decimal
    unit_price: Decimal
    daily_return: Decimal | None
    status: str


@dataclass(frozen=True)
class ProductMetrics:
    policy_id: UUID
    currency: str
    requested_start_date: date
    requested_end_date: date
    base_date: date | None
    base_unit_price: Decimal | None
    effective_end_date: date | None
    period_return: Decimal | None
    initial_net_asset_value: Decimal | None
    final_net_asset_value: Decimal | None
    final_share_quantity: Decimal | None
    final_unit_price: Decimal | None
    contributions: Decimal
    redemptions: Decimal
    closings: tuple[DailyMetric, ...]


def execute(query: ProductMetricsQuery) -> ProductMetrics:
    if query.start_date > query.end_date:
        raise DomainError("A data inicial não pode superar a final.", code="period_invalid")
    policy = policy_view(query.policy_id)
    if policy is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")
    base = (
        DailyClosing.objects.filter(policy_id=query.policy_id, closing_date__lt=query.start_date)
        .order_by("-closing_date")
        .first()
    )
    closings = list(
        DailyClosing.objects.filter(
            policy_id=query.policy_id,
            closing_date__range=(query.start_date, query.end_date),
        ).order_by("closing_date")
    )
    final = (
        DailyClosing.objects.filter(policy_id=query.policy_id, closing_date__lte=query.end_date)
        .order_by("-closing_date")
        .first()
    )
    base_unit_price = base.unit_price if base else INITIAL_UNIT_PRICE if closings else None
    previous_price = base_unit_price
    daily: list[DailyMetric] = []
    for closing in closings:
        daily_return = (
            closing.unit_price / previous_price - Decimal("1")
            if previous_price is not None and previous_price != 0
            else None
        )
        daily.append(
            DailyMetric(
                closing.closing_date,
                closing.net_asset_value,
                closing.share_quantity,
                closing.unit_price,
                daily_return,
                closing.status,
            )
        )
        previous_price = closing.unit_price
    period_return = None
    if (
        final is not None
        and base_unit_price is not None
        and (base is None or base.closing_date < final.closing_date)
    ):
        period_return = final.unit_price / base_unit_price - Decimal("1")
    contributions = Decimal("0")
    redemptions = Decimal("0")
    closed_dates = {item.closing_date for item in closings}
    effects = cast(
        tuple[dict[str, Any], ...],
        ticket_effects_between(query.policy_id, query.start_date, query.end_date),
    )
    for effect in effects:
        if effect["stage"] != "SETTLEMENT" or effect["effect_date"] not in closed_dates:
            continue
        ticket_type = str(effect["transaction_type"])
        if ticket_type not in {"CONTRIBUTION", "REDEMPTION"}:
            continue
        legs = cast(tuple[dict[str, Any], ...], effect["legs"])
        amount = sum(
            (abs(cast(Decimal, leg["quantity"])) for leg in legs if leg["quantity"] is not None),
            Decimal("0"),
        )
        if ticket_type == "CONTRIBUTION":
            contributions += amount
        else:
            redemptions += amount
    return ProductMetrics(
        policy_id=query.policy_id,
        currency=policy.currency,
        requested_start_date=query.start_date,
        requested_end_date=query.end_date,
        base_date=base.closing_date if base else None,
        base_unit_price=base_unit_price,
        effective_end_date=final.closing_date if final else None,
        period_return=period_return,
        initial_net_asset_value=base.net_asset_value if base else None,
        final_net_asset_value=final.net_asset_value if final else None,
        final_share_quantity=final.share_quantity if final else None,
        final_unit_price=final.unit_price if final else None,
        contributions=contributions,
        redemptions=redemptions,
        closings=tuple(daily),
    )
