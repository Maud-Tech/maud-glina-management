"""Ação das telas da apólice e da conta: vincular um prestador num papel.

Exige `accounts.add_servicelink`. O campo `choice` vem como "<id do prestador>:<papel>".
Vinculado, segue direto para o custo dele (`fee_url`); recusado, volta com a mensagem.
"""

from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from maud.modules.accounts.features.link_service_provider.handler import (
    LinkServiceProviderCommand,
    execute,
)
from maud.modules.accounts.screens import account_or_404, product_or_404
from maud.modules.providers.api import role_label
from maud.shared.errors import DomainError
from maud.shared.screens import actor_id


def link(
    request: HttpRequest,
    back: str,
    fee_url: str,
    *,
    policy_id: UUID | None,
    account_id: UUID | None,
) -> HttpResponse:
    provider, _, role = request.POST.get("choice", "").partition(":")
    try:
        provider_id = UUID(provider)
    except ValueError:
        messages.error(request, "Escolha o prestador e o papel.")
        return redirect(back)
    try:
        result = execute(
            LinkServiceProviderCommand(
                actor_id=actor_id(request),
                provider_id=provider_id,
                role=role,
                policy_id=policy_id,
                account_id=account_id,
            )
        )
    except DomainError as error:
        messages.error(request, error.message)
        return redirect(back)
    messages.success(request, f"{result.provider_name} vinculado como {role_label(role).lower()}.")
    return redirect(f"{fee_url}?provider={provider_id}")


@login_required
@permission_required("accounts.add_servicelink", raise_exception=True)
@require_POST
def policy_link(request: HttpRequest, product_id: UUID) -> HttpResponse:
    product = product_or_404(product_id)
    back = reverse("accounts_product", args=[product.id])
    fee_url = reverse("accounts_policy_fee_new", args=[product.id])
    return link(request, back, fee_url, policy_id=product.policy_id, account_id=None)


@login_required
@permission_required("accounts.add_servicelink", raise_exception=True)
@require_POST
def account_link(request: HttpRequest, product_id: UUID, account_id: UUID) -> HttpResponse:
    product = product_or_404(product_id)
    account = account_or_404(product, account_id)
    back = reverse("accounts_detail", args=[product.id, account.id])
    fee_url = reverse("accounts_fee_new", args=[product.id, account.id])
    return link(request, back, fee_url, policy_id=None, account_id=account.id)
