"""Tela operacional de boletas, filtros e estado corrente do processamento."""

from datetime import date
from urllib.parse import urlencode
from uuid import UUID

from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from maud.modules.accounts.api import ACCOUNT_ACTIVE, policy_account_options
from maud.modules.assets.api import asset_views
from maud.modules.products.api import policy_options
from maud.modules.transactions.features.list_tickets.handler import ListTicketsQuery, execute
from maud.modules.transactions.models import CapitalMovementAccount, PolicyProcessingState
from maud.modules.transactions.screens import TICKET_TYPES
from maud.shared.formatting import day, number

TEMPLATE = "modules/transactions/features/list_tickets/page.html"
PAGE_SIZE = 25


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
    items = execute(
        ListTicketsQuery(
            policy_id=policy_id,
            account_id=account_id,
            transaction_type=transaction_type or None,
            date_from=date_from,
            date_to=date_to,
        )
    )
    account_names = {item.id: item.external_id for item in accounts}
    asset_ids = {leg.asset_id for item in items for leg in item.legs}
    assets = asset_views(asset_ids)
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
        rows.append(
            {
                "item": item,
                "type": TICKET_TYPES[item.transaction_type],
                "operation_date": day(item.operation_date),
                "settlement_date": day(item.settlement_date),
                "movement": leg_text,
                "accounts": account_text,
            }
        )
    page = Paginator(rows, PAGE_SIZE).get_page(request.GET.get("page"))
    parameters = request.GET.copy()
    parameters.pop("page", None)
    state = PolicyProcessingState.objects.filter(policy_id=policy_id).first() if policy_id else None
    selected_policy = next((item for item in policies if item.id == policy_id), None)
    capital_accounts = (
        tuple(
            item
            for item in accounts
            if item.status == ACCOUNT_ACTIVE and item.currency == selected_policy.currency
        )
        if selected_policy
        else ()
    )
    capital_account_id = (
        CapitalMovementAccount.objects.filter(
            policy_id=selected_policy.id, currency_id=selected_policy.currency
        )
        .values_list("account_id", flat=True)
        .first()
        if selected_policy
        else None
    )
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
            "state": state,
            "rows": page,
            "page": page,
            "page_query": urlencode(parameters),
            "can_add": request.user.has_perm("transactions.add_transactionticket"),
            "can_change_state": request.user.has_perm("transactions.change_policyprocessingstate"),
            "capital_accounts": capital_accounts,
            "capital_account_id": capital_account_id,
            "can_change_capital_account": request.user.has_perm(
                "transactions.change_capitalmovementaccount"
            ),
        },
    )
