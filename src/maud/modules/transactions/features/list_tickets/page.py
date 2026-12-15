"""Tela operacional de boletas, filtros e estado corrente do processamento."""

from datetime import date
from urllib.parse import urlencode
from uuid import UUID

from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from maud.modules.accounts.api import policy_account_options
from maud.modules.assets.api import asset_views, cash_asset_id, search_asset_options
from maud.modules.products.api import policy_options
from maud.modules.transactions.features.list_tickets.handler import ListTicketsQuery, execute
from maud.modules.transactions.models import PolicyProcessingState
from maud.modules.transactions.screens import TICKET_TYPES
from maud.shared.formatting import day, number

TEMPLATE = "modules/transactions/features/list_tickets/page.html"
PAGE_SIZE = 25
FAMILY_LABELS = {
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
@permission_required("transactions.view_transactionticket", raise_exception=True)
@require_GET
def asset_search(request: HttpRequest) -> JsonResponse:
    """Autocomplete compartilhado pelo cadastro e pelo filtro das boletas."""
    selected_id = _uuid(request.GET.get("id", ""))
    if selected_id is not None:
        selected = asset_views({selected_id})
        items = tuple(selected.values())
    else:
        items = search_asset_options(request.GET.get("q", ""), limit=20)
    return JsonResponse(
        {
            "results": [
                {
                    "id": str(item.id),
                    "name": item.name,
                    "short_name": item.short_name,
                    "family": item.family,
                    "family_label": FAMILY_LABELS.get(item.family, item.family),
                    "currency": item.currency,
                    "is_open_ended_fund": item.is_open_ended_fund,
                    "cash_asset_id": (
                        str(identifier) if (identifier := cash_asset_id(item.currency)) else None
                    ),
                    "ticker": item.primary_ticker,
                    "maturity_date": (
                        item.maturity_date.isoformat() if item.maturity_date else None
                    ),
                    "identifiers": [
                        {"type": identifier.type, "value": identifier.value}
                        for identifier in item.identifiers
                    ],
                }
                for item in items
            ]
        }
    )


@login_required
@permission_required("transactions.view_transactionticket", raise_exception=True)
@require_GET
def ticket_list(request: HttpRequest) -> HttpResponse:
    policies = policy_options()
    policy_id = _uuid(request.GET.get("policy", ""))
    valid_policy_ids = {item.id for item in policies}
    if policy_id not in valid_policy_ids:
        policy_id = policies[0].id if policies else None
    account_id = _uuid(request.GET.get("account", ""))
    accounts = policy_account_options(policy_id) if policy_id else ()
    if account_id not in {item.id for item in accounts}:
        account_id = None
    transaction_type = request.GET.get("type", "")
    if transaction_type not in TICKET_TYPES:
        transaction_type = ""
    date_from = _date(request.GET.get("from", ""))
    date_to = _date(request.GET.get("to", ""))
    selected_asset_ids = frozenset(
        parsed for raw in request.GET.getlist("asset") if (parsed := _uuid(raw)) is not None
    )
    selected_assets = asset_views(set(selected_asset_ids))
    selected_asset_ids = frozenset(selected_assets)
    items = execute(
        ListTicketsQuery(
            policy_id=policy_id,
            account_id=account_id,
            transaction_type=transaction_type or None,
            date_from=date_from,
            date_to=date_to,
            asset_ids=selected_asset_ids,
        )
    )
    account_names = {item.id: item.external_id for item in accounts}
    row_asset_ids = {leg.asset_id for item in items for leg in item.legs}
    assets = asset_views(row_asset_ids)
    search = request.GET.get("q", "").strip().casefold()
    rows = []
    for item in items:
        leg_text = " · ".join(
            f"{assets[leg.asset_id].short_name} {number(leg.quantity, 8)}"
            for leg in item.legs
            if leg.asset_id in assets
        )
        account_text = " · ".join(
            dict.fromkeys(
                account_names.get(leg.account_id, str(leg.account_id)) for leg in item.legs
            )
        )
        haystack = f"{leg_text} {account_text} {item.source_locator}".casefold()
        if search and search not in haystack:
            continue
        primary_leg = next(
            (leg for leg in item.legs if assets[leg.asset_id].family != "CASH"),
            item.legs[0],
        )
        primary_asset = assets[primary_leg.asset_id]
        cash_leg = next((leg for leg in item.legs if assets[leg.asset_id].family == "CASH"), None)
        financial = primary_leg.financial_amount
        if financial is None and cash_leg is not None and cash_leg.quantity is not None:
            financial = abs(cash_leg.quantity)
        rows.append(
            {
                "item": item,
                "type": TICKET_TYPES[item.transaction_type],
                "operation_date": day(item.operation_date),
                "settlement_date": day(item.settlement_date),
                "movement": leg_text,
                "accounts": account_text,
                "asset": primary_asset,
                "quantity": number(primary_leg.quantity, 8),
                "financial": number(financial, 2),
            }
        )
    page = Paginator(rows, PAGE_SIZE).get_page(request.GET.get("page"))
    parameters = request.GET.copy()
    parameters.pop("page", None)
    state = PolicyProcessingState.objects.filter(policy_id=policy_id).first() if policy_id else None
    selected_policy = next((item for item in policies if item.id == policy_id), None)
    return render(
        request,
        TEMPLATE,
        {
            "policies": policies,
            "selected_policy": selected_policy,
            "policy_id": policy_id,
            "accounts": accounts,
            "account_id": account_id,
            "transaction_types": TICKET_TYPES.items(),
            "transaction_type": transaction_type,
            "date_from": date_from,
            "date_to": date_to,
            "search": request.GET.get("q", "").strip(),
            "selected_assets": tuple(selected_assets[item_id] for item_id in selected_asset_ids),
            "state": state,
            "rows": page,
            "page": page,
            "page_query": urlencode(parameters),
            "can_add": request.user.has_perm("transactions.add_transactionticket"),
        },
    )
