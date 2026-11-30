"""Ação da tela da conta: ativar, inativar ou encerrar. Exige `accounts.change_policyaccount`."""

from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from maud.modules.accounts.display import STATUS
from maud.modules.accounts.features.change_account_status.handler import (
    ChangeAccountStatusCommand,
    execute,
)
from maud.modules.accounts.screens import account_or_404, product_or_404
from maud.shared.errors import DomainError
from maud.shared.screens import actor_id


@login_required
@permission_required("accounts.change_policyaccount", raise_exception=True)
@require_POST
def account_status(request: HttpRequest, product_id: UUID, account_id: UUID) -> HttpResponse:
    product = product_or_404(product_id)
    account = account_or_404(product, account_id)
    try:
        changed = execute(
            ChangeAccountStatusCommand(
                actor_id=actor_id(request),
                account_id=account.id,
                status=request.POST.get("status", ""),
                reason=request.POST.get("reason", ""),
            )
        )
    except DomainError as error:
        messages.error(request, error.message)
    else:
        messages.success(request, f"Conta agora está {STATUS[changed.status].lower()}.")
    return redirect(reverse("accounts_detail", args=[product.id, account.id]))
