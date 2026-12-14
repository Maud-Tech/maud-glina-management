"""Ação web para escolher a conta padrão de aportes e resgates automáticos."""

from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from maud.modules.products.api import policy_view
from maud.modules.transactions.features.set_capital_movement_account.handler import (
    SetCapitalMovementAccountCommand,
    execute,
)
from maud.shared.errors import DomainError, NotFoundError


def _list_url(policy_id: UUID) -> str:
    policy = policy_view(policy_id)
    if policy:
        return reverse("accounts_product", args=[policy.product_id])
    return reverse("transactions_list")


@login_required
@permission_required("transactions.change_capitalmovementaccount", raise_exception=True)
@require_POST
def capital_movement_account(request: HttpRequest, policy_id: UUID) -> HttpResponse:
    policy = policy_view(policy_id)
    if policy is None:
        raise Http404
    try:
        account_id = UUID(request.POST.get("account_id", ""))
    except ValueError:
        messages.error(request, "Selecione uma conta padrão válida.")
        return redirect(_list_url(policy_id))

    currency = policy.currency
    try:
        execute(
            SetCapitalMovementAccountCommand(
                policy_id=policy_id,
                currency=currency,
                account_id=account_id,
            )
        )
    except (DomainError, NotFoundError) as error:
        messages.error(request, error.message)
    else:
        messages.success(request, f"Conta padrão em {currency} atualizada.")
    return redirect(_list_url(policy_id))
