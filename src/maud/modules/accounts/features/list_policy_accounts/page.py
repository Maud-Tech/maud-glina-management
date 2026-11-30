"""Aba Contas do produto: as contas da apólice e o custo da seguradora.

Exige `accounts.view_policyaccount`. Abrir conta exige `add_policyaccount` e apólice ativa;
versão nova do custo, `add_feeschedule`.
"""

from typing import Any
from uuid import UUID

from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from maud.modules.accounts.display import STATUS, STATUS_STYLE, TYPES, fee_details, fee_summary
from maud.modules.accounts.features.list_fee_schedules.handler import (
    FeeScheduleItem,
    ListFeeSchedulesQuery,
)
from maud.modules.accounts.features.list_fee_schedules.handler import execute as list_fees
from maud.modules.accounts.features.list_policy_accounts.handler import (
    ListPolicyAccountsQuery,
    execute,
)
from maud.modules.accounts.queries import fee_in_force
from maud.modules.accounts.screens import product_head, product_or_404
from maud.modules.entities.api import reference_queryset
from maud.modules.products.api import POLICY_ACTIVE, policy_view
from maud.shared.clock import get_clock
from maud.shared.formatting import day

TEMPLATE = "modules/accounts/features/list_policy_accounts/page.html"


def version_rows(items: list[FeeScheduleItem]) -> list[dict[str, Any]]:
    """Versões do custo com o que cada uma é hoje: em vigor, próxima ou substituída."""
    today = get_clock().now().date()
    rows = []
    for item in items:
        fee = item.fee
        if item.in_force:
            when, style = f"Em vigor desde {day(fee.effective_from)}", "active"
        elif fee.effective_from > today:
            when, style = f"Vale a partir de {day(fee.effective_from)}", "draft"
        else:
            when, style = f"Substituída · valeu a partir de {day(fee.effective_from)}", "closed"
        rows.append(
            {
                "fee": fee,
                "when": when,
                "style": style,
                "summary": fee_summary(fee),
                "details": fee_details(fee),
                "author": day(fee.created_at),
            }
        )
    return rows


@login_required
@permission_required("accounts.view_policyaccount", raise_exception=True)
@require_GET
def accounts_product(request: HttpRequest, product_id: UUID) -> HttpResponse:
    product = product_or_404(product_id)
    context: dict[str, Any] = {**product_head(product, request.user), "policy": None}
    policy = policy_view(product.policy_id) if product.policy_id else None
    if policy is not None:
        today = get_clock().now().date()
        items = execute(ListPolicyAccountsQuery(policy_id=policy.id))
        rows = []
        for item in items:
            fee = fee_in_force(today, account_id=item.id)
            rows.append(
                {
                    "item": item,
                    "type": TYPES.get(item.account_type, item.account_type),
                    "status": STATUS[item.status],
                    "style": STATUS_STYLE[item.status],
                    "fee": f"v{fee.version} · {fee_summary(fee)}" if fee else "",
                }
            )
        insurer = (
            reference_queryset("entity")
            .filter(pk=policy.insurer_entity_id)
            .values_list("display_name", flat=True)
            .first()
        )
        insurer_fees = version_rows(list_fees(ListFeeSchedulesQuery(policy_id=policy.id)))
        in_force = next((row for row in insurer_fees if row["style"] == "active"), None)
        context.update(
            policy=policy,
            rows=rows,
            active_count=sum(1 for item in items if item.status == "ACTIVE"),
            total=len(items),
            insurer=insurer or "—",
            insurer_fees=insurer_fees,
            insurer_fee_now=in_force,
            can_open=request.user.has_perm("accounts.add_policyaccount")
            and policy.status == POLICY_ACTIVE,
            can_fee=request.user.has_perm("accounts.add_feeschedule"),
        )
    return render(request, TEMPLATE, context)
