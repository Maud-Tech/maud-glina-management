"""Aba Prestadores e custos do produto: todos os prestadores num lugar só (ADR 0014).

A tela mostra cada papel como um campo para adicionar ou alterar; onde gravar é regra do sistema
(`domain/placement.py`): seguradora na apólice (tela da apólice), securitizadora, gestora e
estruturadora como vínculo da apólice, custodiante e corretora na conta (tela da conta).

A estruturadora (empresa dona da instalação) não se escolhe: a linha mostra a empresa e só deixa
cadastrar o custo.

Exige `accounts.view_policyaccount`. Custo novo: `add_feeschedule`. Adicionar: `add_policyprovider`.
Alterar e desvincular: `change_policyprovider`. Seguradora: `products.change_policy`. Custodiante e
corretora: `accounts.change_policyaccount`.
"""

from collections import defaultdict
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET

from maud.modules.accounts.display import STATUS, STATUS_STYLE, TYPES, fee_details, fee_summary
from maud.modules.accounts.domain.placement import POLICY_SLOTS, STRUCTURER
from maud.modules.accounts.features.list_fee_schedules.handler import ListFeeSchedulesQuery
from maud.modules.accounts.features.list_fee_schedules.handler import execute as list_fees
from maud.modules.accounts.features.list_policy_accounts.handler import (
    ListPolicyAccountsQuery,
)
from maud.modules.accounts.features.list_policy_accounts.handler import (
    execute as list_accounts,
)
from maud.modules.accounts.features.list_service_providers.handler import (
    ListServiceProvidersQuery,
    ServiceProviderItem,
    execute,
)
from maud.modules.accounts.responses import FeeScheduleResponse
from maud.modules.accounts.screens import product_head, product_or_404, version_rows
from maud.modules.products.api import POLICY_ACTIVE, policy_view
from maud.modules.providers.api import BROKER, provider_choices, role_label, structurer
from maud.shared.clock import get_clock
from maud.shared.formatting import money, number

TEMPLATE = "modules/accounts/features/list_service_providers/page.html"
FROM_HERE = "from=providers"
MONTHS_IN = {"MONTHLY": 1, "QUARTERLY": 3, "ANNUAL": 12}


def _row(
    item: ServiceProviderItem | None,
    role: str,
    owner: dict[str, UUID | None],
    fee_url: str,
) -> dict[str, Any]:
    """Uma linha da aba: papel, prestador (ou não informado), custo em vigor e versões."""
    fee = item.fee_in_force if item else None
    versions = (
        version_rows(list_fees(ListFeeSchedulesQuery(**owner, provider_id=item.provider_id)))
        if item and item.provider_id
        else []
    )
    provider_id = item.provider_id if item else None
    return {
        "role": role,
        "role_label": role_label(role),
        "name": item.name if item else "",
        "provider_id": provider_id,
        "link_id": item.link_id if item else None,
        "fee": fee,
        "fee_summary": fee_summary(fee) if fee else "",
        "fee_details": fee_details(fee) if fee else "",
        "versions": versions if len(versions) > 1 else [],
        "has_fee_history": bool(versions),
        "fee_url": f"{fee_url}?provider={provider_id}&{FROM_HERE}" if provider_id else "",
        "choices": [
            (pid, name) for pid, name in provider_choices(role) if pid != str(provider_id or "")
        ],
    }


def _totals(fees: list[FeeScheduleResponse]) -> dict[str, Any]:
    """Taxa anual somada (% a.a.) e custo fixo por mês, por moeda."""
    rate = sum((fee.variable_rate_pct or Decimal(0) for fee in fees), Decimal(0))
    fixed: dict[str, Decimal] = defaultdict(Decimal)
    for fee in fees:
        if fee.fixed_amount:
            fixed[fee.currency] += fee.fixed_amount / MONTHS_IN.get(fee.fixed_period, 1)
    return {
        "rate": f"{number(rate, 2)}% a.a.",
        "fixed": " + ".join(money(code, value) for code, value in sorted(fixed.items())),
    }


def _fix_structurer(row: dict[str, Any]) -> None:
    """Estruturadora é a empresa dona da instalação: não se escolhe, só se define o custo.

    Ainda sem vínculo na apólice, a linha já mostra a empresa; "Cadastrar custo" vincula e segue
    para o custo.
    """
    row["fixed"] = True
    if row["link_id"]:
        return
    owner = structurer()
    if owner is not None:
        row.update(name=owner.name, provider_id=owner.id, start_fee=True)


@login_required
@permission_required("accounts.view_policyaccount", raise_exception=True)
@require_GET
def providers_product(request: HttpRequest, product_id: UUID) -> HttpResponse:
    product = product_or_404(product_id)
    context: dict[str, Any] = {**product_head(product, request.user, on="providers")}
    context["policy"] = policy = policy_view(product.policy_id) if product.policy_id else None
    if policy is None:
        return render(request, TEMPLATE, context)

    user = request.user
    open_policy = policy.status == POLICY_ACTIVE
    policy_owner: dict[str, UUID | None] = {"policy_id": policy.id, "account_id": None}
    policy_fee_url = reverse("accounts_policy_fee_new", args=[product.id])
    items = execute(ListServiceProvidersQuery(policy_id=policy.id))
    insurer, links = items[0], items[1:]
    by_role = {item.role: item for item in links}

    product_rows = [_row(insurer, insurer.role, policy_owner, policy_fee_url)]
    product_rows[0]["edit_url"] = reverse("products_policy_edit", args=[product.id])
    product_rows += [
        _row(by_role.get(role), role, policy_owner, policy_fee_url) for role in POLICY_SLOTS
    ]
    product_rows += [
        _row(item, item.role, policy_owner, policy_fee_url)
        for item in links
        if item.role not in POLICY_SLOTS
    ]
    _fix_structurer(next(row for row in product_rows if row["role"] == STRUCTURER))

    account_sections: list[dict[str, Any]] = []
    for account in list_accounts(ListPolicyAccountsQuery(policy_id=policy.id)):
        owner: dict[str, UUID | None] = {"policy_id": None, "account_id": account.id}
        fee_url = reverse("accounts_fee_new", args=[product.id, account.id])
        edit_url = reverse("accounts_edit", args=[product.id, account.id])
        account_items = execute(ListServiceProvidersQuery(account_id=account.id))
        broker = next((item for item in account_items if item.role == BROKER), None)
        rows = [_row(account_items[0], account_items[0].role, owner, fee_url)]
        rows.append(_row(broker, BROKER, owner, fee_url))
        editable = account.status != "CLOSED"
        rows[0]["edit_url"] = edit_url if editable and account.status == "DRAFT" else ""
        rows[1]["edit_url"] = edit_url if editable else ""
        rows[0]["needs_fee_to_activate"] = account.status == "DRAFT" and rows[0]["fee"] is None
        account_sections.append(
            {
                "account": account,
                "type": TYPES.get(account.account_type, account.account_type),
                "status": STATUS[account.status],
                "style": STATUS_STYLE[account.status],
                "url": reverse("accounts_detail", args=[product.id, account.id]),
                "rows": rows,
                "open": editable,
            }
        )

    every_row = product_rows + [row for section in account_sections for row in section["rows"]]
    filled = [row for row in every_row if row["provider_id"] or row["name"]]
    fees = [row["fee"] for row in every_row if row["fee"]]
    missing = [
        row["role_label"]
        for row in product_rows[1:]
        if row["role"] in POLICY_SLOTS and not row["name"]
    ]
    context.update(
        product_rows=product_rows,
        account_sections=account_sections,
        filled_count=len(filled),
        fee_count=len(fees),
        without_fee=len(filled) - len(fees),
        totals=_totals(fees),
        missing=missing,
        today=get_clock().now().date(),
        can_fee=user.has_perm("accounts.add_feeschedule") and open_policy,
        can_link=user.has_perm("accounts.add_policyprovider") and open_policy,
        can_change=user.has_perm("accounts.change_policyprovider") and open_policy,
        can_edit_policy=user.has_perm("products.change_policy") and open_policy,
        can_edit_account=user.has_perm("accounts.change_policyaccount"),
        can_register_provider=user.has_perm("providers.add_serviceprovider"),
        link_url=reverse("accounts_policy_link", args=[product.id]),
    )
    return render(request, TEMPLATE, context)
