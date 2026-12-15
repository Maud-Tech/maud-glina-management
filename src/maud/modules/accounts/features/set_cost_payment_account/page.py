"""Ação web para escolher a conta pagadora padrão de custos."""

from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from maud.modules.accounts.features.set_cost_payment_account.handler import (
    SetCostPaymentAccountCommand,
    execute,
)
from maud.modules.products.api import policy_view
from maud.shared.errors import DomainError, NotFoundError
from maud.shared.screens import actor_id


@login_required
@permission_required("accounts.change_costpaymentaccount", raise_exception=True)
@require_POST
def cost_payment_account(request: HttpRequest, policy_id: UUID) -> HttpResponse:
    policy = policy_view(policy_id)
    if policy is None:
        raise Http404
    target = reverse("accounts_product", args=[policy.product_id])
    try:
        account_id = UUID(request.POST.get("account_id", ""))
    except ValueError:
        messages.error(request, "Selecione uma conta pagadora válida.")
        return redirect(target)
    try:
        execute(
            SetCostPaymentAccountCommand(
                actor_id=actor_id(request),
                policy_id=policy_id,
                currency=policy.currency,
                account_id=account_id,
            )
        )
    except (DomainError, NotFoundError) as error:
        messages.error(request, error.message)
    else:
        messages.success(request, f"Conta pagadora em {policy.currency} atualizada.")
    return redirect(target)
