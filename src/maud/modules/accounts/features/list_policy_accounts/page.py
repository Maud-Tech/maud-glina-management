"""Aba Contas do produto: as contas da apólice, o custodiante e o custo dele.

Os prestadores e custos ficam na aba Prestadores e custos (ADR 0014).
Exige `accounts.view_policyaccount`. Abrir conta exige `add_policyaccount` e apólice ativa.
"""

from typing import Any
from uuid import UUID

from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from maud.modules.accounts.display import STATUS, STATUS_STYLE, TYPES, fee_summary
from maud.modules.accounts.features.list_policy_accounts.handler import (
    ListPolicyAccountsQuery,
    execute,
)
from maud.modules.accounts.models import CostPaymentAccount, PolicyAccount
from maud.modules.accounts.queries import fee_in_force
from maud.modules.accounts.screen_extensions import policy_accounts_panels
from maud.modules.accounts.screens import product_head, product_or_404, provider_section
from maud.modules.products.api import POLICY_ACTIVE, policy_view
from maud.shared.clock import get_clock

TEMPLATE = "modules/accounts/features/list_policy_accounts/page.html"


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
        custodians = dict(
            PolicyAccount.objects.filter(policy_id=policy.id).values_list("id", "custodian_id")
        )
        for item in items:
            fee = fee_in_force(today, account_id=item.id, provider_id=custodians[item.id])
            rows.append(
                {
                    "item": item,
                    "type": TYPES.get(item.account_type, item.account_type),
                    "status": STATUS[item.status],
                    "style": STATUS_STYLE[item.status],
                    "fee": f"v{fee.version} · {fee_summary(fee)}" if fee else "",
                }
            )
        section = provider_section(product, request, policy_id=policy.id)
        insurer = section["providers"][0]
        context.update(
            section,
            policy=policy,
            rows=rows,
            active_count=sum(1 for item in items if item.status == "ACTIVE"),
            total=len(items),
            insurer=insurer["item"].name or "—",
            insurer_fee_now=insurer,
            can_open=request.user.has_perm("accounts.add_policyaccount")
            and policy.status == POLICY_ACTIVE,
            account_panels=policy_accounts_panels(policy.id, policy.currency, request.user),
            cost_payment={
                "policy_id": policy.id,
                "currency": policy.currency,
                "accounts": tuple(
                    item
                    for item in items
                    if item.status == "ACTIVE" and item.currency == policy.currency
                ),
                "account_id": CostPaymentAccount.objects.filter(
                    policy_id=policy.id, currency_id=policy.currency
                )
                .values_list("account_id", flat=True)
                .first(),
                "can_change": request.user.has_perm("accounts.change_costpaymentaccount"),
            },
        )
    return render(request, TEMPLATE, context)
