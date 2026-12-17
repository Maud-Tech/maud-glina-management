"""Tela do extrato econômico por data de reconhecimento."""

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from maud.modules.accounts.api import policy_account_options
from maud.modules.positions.features.view_policy_statement.handler import (
    PolicyStatementQuery,
    execute,
)
from maud.modules.positions.models import DailyClosing
from maud.modules.products.api import policy_options
from maud.shared.clock import get_clock
from maud.shared.formatting import day, money, number

TEMPLATE = "modules/positions/features/view_policy_statement/page.html"
TYPES = {
    "": "Todos",
    "BUY": "Compra",
    "SELL": "Venda",
    "TRANSFER": "Transferência",
    "CONTRIBUTION": "Aporte",
    "REDEMPTION": "Resgate",
    "ASSET_EVENT": "Evento do ativo",
    "COST": "Custo",
    "COST_PAYMENT": "Pagamento de custo",
}
STAGES = {
    "OPERATION": "Operação",
    "QUOTATION": "Cotização",
    "RECOGNITION": "Reconhecimento",
    "SETTLEMENT": "Liquidação",
    "ACCRUAL": "Apropriação",
}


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


def _signed(value: Decimal | None, currency: str) -> tuple[str, str]:
    if value is None:
        return "—", ""
    prefix = "+ " if value > 0 else "− " if value < 0 else ""
    css = "positive" if value > 0 else "negative" if value < 0 else ""
    return prefix + money(currency, abs(value)), css


@login_required
@permission_required("positions.view_closedposition", raise_exception=True)
@require_GET
def policy_statement(request: HttpRequest) -> HttpResponse:
    policies = policy_options()
    policy_id = _uuid(request.GET.get("policy", ""))
    if policy_id not in {item.id for item in policies}:
        policy_id = policies[0].id if policies else None
    accounts = policy_account_options(policy_id) if policy_id else ()
    account_id = _uuid(request.GET.get("account", ""))
    if account_id not in {item.id for item in accounts}:
        account_id = None
    ticket_type = request.GET.get("type", "")
    if ticket_type not in TYPES:
        ticket_type = ""
    latest = (
        DailyClosing.objects.filter(policy_id=policy_id)
        .order_by("-closing_date")
        .values_list("closing_date", flat=True)
        .first()
        if policy_id
        else None
    )
    end = _date(request.GET.get("to", ""), latest or get_clock().now().date())
    start = _date(request.GET.get("from", ""), end - timedelta(days=30))
    result = (
        execute(PolicyStatementQuery(policy_id, start, end, account_id, ticket_type))
        if policy_id
        else None
    )
    rows = []
    if result:
        for item in result.rows:
            financial, financial_class = _signed(item.financial_amount, item.currency)
            shares = (
                ("+ " if item.policy_share_quantity > 0 else "− ")
                + number(abs(item.policy_share_quantity), 8)
                if item.policy_share_quantity
                else "—"
            )
            rows.append(
                {
                    "date": day(item.effect_date),
                    "stage": STAGES[item.stage],
                    "type": TYPES[item.transaction_type],
                    "asset": item.asset_name,
                    "account": item.account_name,
                    "custodian": item.custodian_name,
                    "operation": day(item.operation_date),
                    "quotation": day(item.quotation_date),
                    "settlement": day(item.settlement_date),
                    "quantity": number(item.quantity, 8),
                    "shares": shares,
                    "financial": financial,
                    "financial_class": financial_class,
                }
            )
    return render(
        request,
        TEMPLATE,
        {
            "policies": policies,
            "policy_id": policy_id,
            "accounts": accounts,
            "account_id": account_id,
            "types": TYPES.items(),
            "ticket_type": ticket_type,
            "start": start,
            "end": end,
            "result": result,
            "rows": rows,
            "initial_nav": money(result.currency, result.initial_net_asset_value)
            if result
            else "—",
            "final_nav": money(result.currency, result.final_net_asset_value) if result else "—",
            "contributions": money(result.currency, result.contributions) if result else "—",
            "redemptions": money(result.currency, result.redemptions) if result else "—",
        },
    )
