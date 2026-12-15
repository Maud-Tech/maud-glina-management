"""Tela da posição calculada por apólice, conta e lote."""

from datetime import date
from uuid import UUID

from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from maud.modules.accounts.api import policy_account_options
from maud.modules.positions.features.view_policy_holdings.handler import (
    PolicyHoldingsQuery,
    execute,
)
from maud.modules.products.api import policy_options
from maud.shared.formatting import day, money, number

TEMPLATE = "modules/positions/features/view_policy_holdings/page.html"
FAMILIES = {
    "": "Todas",
    "CASH": "Caixa",
    "EQUITY": "Renda variável",
    "DEBT": "Instrumento de dívida",
    "FUND": "Fundo",
    "GENERIC": "Ativo genérico",
}


def _uuid(raw: str) -> UUID | None:
    try:
        return UUID(raw) if raw else None
    except ValueError:
        return None


def _date(raw: str) -> date | None:
    try:
        return date.fromisoformat(raw) if raw else None
    except ValueError:
        return None


@login_required
@permission_required("positions.view_closedposition", raise_exception=True)
@require_GET
def policy_holdings(request: HttpRequest) -> HttpResponse:
    policies = policy_options()
    policy_id = _uuid(request.GET.get("policy", ""))
    if policy_id not in {item.id for item in policies}:
        policy_id = policies[0].id if policies else None
    accounts = policy_account_options(policy_id) if policy_id else ()
    account_id = _uuid(request.GET.get("account", ""))
    if account_id not in {item.id for item in accounts}:
        account_id = None
    family = request.GET.get("family", "")
    if family not in FAMILIES:
        family = ""
    requested = _date(request.GET.get("date", ""))
    result = (
        execute(PolicyHoldingsQuery(policy_id, requested, account_id, family))
        if policy_id
        else None
    )
    rows = []
    obligations = []
    if result:
        rows = [
            {
                "asset": item.asset_name,
                "family": FAMILIES.get(item.asset_family, item.asset_family),
                "account": item.account_name,
                "custodian": item.custodian_name,
                "currency": item.currency,
                "open_date": day(item.open_date),
                "quantity": number(item.quantity, 8),
                "open_price": number(item.open_price, 12),
                "current_price": number(item.current_price, 12),
                "value": money(result.currency, item.market_value),
                "weight": f"{number(item.weight * 100, 2)}%" if item.weight is not None else "—",
            }
            for item in result.rows
        ]
        obligations = [
            {
                "nature": "A receber" if item.nature == "RECEIVABLE" else "A pagar",
                "class": "positive" if item.nature == "RECEIVABLE" else "negative",
                "account": item.account_name,
                "currency": item.currency,
                "amount": money(item.currency, abs(item.amount)),
                "ticket": str(item.ticket_id),
            }
            for item in result.obligations
        ]
    return render(
        request,
        TEMPLATE,
        {
            "policies": policies,
            "policy_id": policy_id,
            "accounts": accounts,
            "account_id": account_id,
            "families": FAMILIES.items(),
            "family": family,
            "requested": requested,
            "result": result,
            "rows": rows,
            "obligations": obligations,
            "nav": money(result.currency, result.net_asset_value) if result else "—",
            "invested": money(result.currency, result.invested_value) if result else "—",
            "cash": money(result.currency, result.cash_value) if result else "—",
            "receivable": money(result.currency, result.receivable_value) if result else "—",
            "payable": money(result.currency, result.payable_value) if result else "—",
        },
    )
