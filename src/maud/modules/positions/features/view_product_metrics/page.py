"""Tela das métricas calculadas por produto e período."""

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from maud.modules.positions.features.view_product_metrics.handler import (
    ProductMetricsQuery,
    execute,
)
from maud.modules.positions.models import DailyClosing
from maud.modules.products.api import policy_options
from maud.shared.clock import get_clock
from maud.shared.formatting import day, money, number

TEMPLATE = "modules/positions/features/view_product_metrics/page.html"


def _uuid(raw: str) -> UUID | None:
    try:
        return UUID(raw) if raw else None
    except ValueError:
        return None


def _date(raw: str, default: date) -> date:
    try:
        return date.fromisoformat(raw) if raw else default
    except ValueError:
        return default


def _percent(value: Decimal | None) -> str:
    return "—" if value is None else f"{number(value * 100, 2)}%"


@login_required
@permission_required("positions.view_closedposition", raise_exception=True)
@require_GET
def product_metrics(request: HttpRequest) -> HttpResponse:
    policies = policy_options()
    policy_id = _uuid(request.GET.get("policy", ""))
    if policy_id not in {item.id for item in policies}:
        policy_id = policies[0].id if policies else None
    latest = (
        DailyClosing.objects.filter(policy_id=policy_id)
        .order_by("-closing_date")
        .values_list("closing_date", flat=True)
        .first()
        if policy_id
        else None
    )
    default_end = latest or get_clock().now().date()
    end = _date(request.GET.get("to", ""), default_end)
    start = _date(request.GET.get("from", ""), end - timedelta(days=30))
    selected = next((item for item in policies if item.id == policy_id), None)
    result = execute(ProductMetricsQuery(policy_id, start, end)) if policy_id else None
    rows = []
    if result:
        rows = [
            {
                "date": day(item.closing_date),
                "nav": money(result.currency, item.net_asset_value),
                "shares": number(item.share_quantity, 8),
                "unit_price": number(item.unit_price, 12),
                "return": _percent(item.daily_return),
                "return_class": "positive"
                if item.daily_return is not None and item.daily_return >= 0
                else "negative",
                "status": "Preliminar"
                if item.status == "PRELIMINARY"
                else "Definitivo"
                if item.status == "FINAL"
                else item.status,
            }
            for item in reversed(result.closings)
        ]
    return render(
        request,
        TEMPLATE,
        {
            "policies": policies,
            "policy_id": policy_id,
            "selected": selected,
            "start": start,
            "end": end,
            "result": result,
            "rows": rows,
            "period_return": _percent(result.period_return) if result else "—",
            "return_class": "positive"
            if result and result.period_return is not None and result.period_return >= 0
            else "negative",
            "final_nav": money(result.currency, result.final_net_asset_value) if result else "—",
            "final_shares": number(result.final_share_quantity, 8) if result else "—",
            "final_price": number(result.final_unit_price, 12) if result else "—",
            "initial_nav": money(result.currency, result.initial_net_asset_value)
            if result
            else "—",
            "contributions": money(result.currency, result.contributions) if result else "—",
            "redemptions": money(result.currency, result.redemptions) if result else "—",
        },
    )
