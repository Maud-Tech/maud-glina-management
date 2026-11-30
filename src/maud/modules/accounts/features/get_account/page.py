"""Tela da conta: custo em vigor, versões, operação, conciliação e histórico.

Exige `accounts.view_policyaccount`. Os botões de status seguem a regra (só os permitidos a
partir do status atual) e pedem confirmação; ativar sem custo em vigor explica o que falta.
"""

from typing import Any
from uuid import UUID

from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from maud.modules.accounts.display import (
    CHANNELS,
    EXECUTORS,
    FREQUENCIES,
    IDENTIFIERS,
    SOURCES,
    STATUS,
    STATUS_STYLE,
    TYPES,
    fee_details,
    fee_summary,
    history_rows,
)
from maud.modules.accounts.domain.account import ALLOWED_STATUS_CHANGES, AccountStatus
from maud.modules.accounts.features.get_account.handler import GetAccountQuery, execute
from maud.modules.accounts.features.list_account_history.handler import (
    ListAccountHistoryQuery,
)
from maud.modules.accounts.features.list_account_history.handler import (
    execute as list_history,
)
from maud.modules.accounts.features.list_fee_schedules.handler import ListFeeSchedulesQuery
from maud.modules.accounts.features.list_fee_schedules.handler import execute as list_fees
from maud.modules.accounts.features.list_policy_accounts.page import version_rows
from maud.modules.accounts.screens import account_or_404, product_or_404
from maud.modules.products.api import POLICY_ACTIVE, policy_view
from maud.modules.providers.api import provider_names, provider_view
from maud.shared.formatting import day

TEMPLATE = "modules/accounts/features/get_account/page.html"
STATUS_ACTIONS: dict[AccountStatus, dict[str, Any]] = {
    AccountStatus.ACTIVE: {
        "label": "Ativar",
        "title": "Ativar a conta?",
        "text": "A conta passa a valer para a apólice, com o custo do custodiante em vigor.",
        "confirm": "Ativar",
        "primary": True,
    },
    AccountStatus.INACTIVE: {
        "label": "Inativar",
        "title": "Inativar a conta?",
        "text": "A conta fica parada até ser ativada de novo. O custo e o histórico continuam.",
        "confirm": "Inativar",
    },
    AccountStatus.CLOSED: {
        "label": "Encerrar",
        "title": "Encerrar a conta?",
        "text": "Encerrada é definitivo. O histórico e as versões de custo continuam guardados.",
        "confirm": "Encerrar conta",
        "danger": True,
    },
}


@login_required
@permission_required("accounts.view_policyaccount", raise_exception=True)
@require_GET
def account_detail(request: HttpRequest, product_id: UUID, account_id: UUID) -> HttpResponse:
    product = product_or_404(product_id)
    account = account_or_404(product, account_id)
    detail = execute(GetAccountQuery(account_id=account.id))
    policy = policy_view(account.policy_id)
    policy_active = policy is not None and policy.status == POLICY_ACTIVE
    status = AccountStatus(account.status)
    can_change = request.user.has_perm("accounts.change_policyaccount")

    actions = []
    if can_change:
        for target in (AccountStatus.ACTIVE, AccountStatus.INACTIVE, AccountStatus.CLOSED):
            if target not in ALLOWED_STATUS_CHANGES[status]:
                continue
            missing = []
            if target is AccountStatus.ACTIVE:
                if not policy_active:
                    missing.append("a apólice estar ativa")
                if detail.fee_in_force is None:
                    missing.append("o custo do custodiante em vigor")
            actions.append({"status": target.value, **STATUS_ACTIONS[target], "missing": missing})

    custodian = provider_view(account.custodian_id)
    history = list_history(
        ListAccountHistoryQuery(policy_id=account.policy_id, account_id=account.id)
    )
    ids = {str(account.custodian_id), *([str(account.broker_id)] if account.broker_id else [])}
    ids |= {
        str(value)
        for entry in history
        for field, pair in entry.changes.items()
        if field in {"custodian", "broker", "provider"}
        for value in pair
        if value
    }
    names = {str(k): v for k, v in provider_names([UUID(i) for i in ids]).items()}
    fee = detail.fee_in_force
    title_start, _, title_last = f"Conta {account.external_id}".rpartition(" ")
    context: dict[str, Any] = {
        "product": product,
        "account": account,
        "policy": policy,
        "title_start": title_start,
        "title_last": title_last,
        "status_label": STATUS[account.status],
        "status_style": STATUS_STYLE[account.status],
        "type_label": TYPES.get(account.account_type, account.account_type),
        "custodian": detail.custodian,
        "broker": detail.broker,
        "executor": detail.broker
        if account.executed_by == "BROKER"
        else EXECUTORS.get(account.executed_by, "").lower(),
        "fee": fee,
        "fee_summary": fee_summary(fee) if fee else "",
        "fee_details": fee_details(fee) if fee else "",
        "versions": version_rows(list_fees(ListFeeSchedulesQuery(account_id=account.id))),
        "validity_until": day(account.effective_until)
        if account.effective_until
        else "até a apólice acabar",
        "operation": [
            ("Quem executa", detail.broker if account.executed_by == "BROKER" else "Custodiante"),
            ("Canal das ordens", CHANNELS.get(account.order_channel, account.order_channel)),
            ("Conta de caixa", account.cash_account_id or "—"),
            ("BIC/SWIFT do custodiante", (custodian.swift_bic if custodian else "") or "—"),
            (
                "Extrato",
                f"{SOURCES.get(account.statement_source, '')}, "
                f"{FREQUENCIES.get(account.statement_frequency, '').lower()}",
            ),
            ("Identificador dos ativos", IDENTIFIERS.get(account.asset_identifier, "")),
            ("Observações", account.notes or "—"),
        ],
        "history": history_rows(history, names),
        "actions": actions,
        "can_edit": can_change and status is not AccountStatus.CLOSED,
        "can_fee": request.user.has_perm("accounts.add_feeschedule")
        and status is not AccountStatus.CLOSED,
    }
    return render(request, TEMPLATE, context)
