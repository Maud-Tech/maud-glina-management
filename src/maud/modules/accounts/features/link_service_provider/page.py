"""Ação da aba Prestadores e custos (e da aba Contas): vincular um prestador à apólice num papel.

Exige `accounts.add_policyprovider`. O campo `choice` vem como "<id do prestador>:<papel>".
Vinculado, segue direto para o custo dele; recusado, volta com a mensagem. A conta não recebe
vínculo (ADR 0014).
"""

from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from maud.modules.accounts.features.link_service_provider.handler import (
    LinkServiceProviderCommand,
    execute,
)
from maud.modules.accounts.screens import product_or_404
from maud.modules.providers.api import role_label
from maud.shared.errors import DomainError
from maud.shared.screens import actor_id


@login_required
@permission_required("accounts.add_policyprovider", raise_exception=True)
@require_POST
def policy_link(request: HttpRequest, product_id: UUID) -> HttpResponse:
    product = product_or_404(product_id)
    if product.policy_id is None:
        raise Http404
    from_tab = request.GET.get("from") == "providers"
    back = reverse("accounts_providers" if from_tab else "accounts_product", args=[product.id])
    fee_url = reverse("accounts_policy_fee_new", args=[product.id])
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
                policy_id=product.policy_id,
            )
        )
    except DomainError as error:
        messages.error(request, error.message)
        return redirect(back)
    messages.success(request, f"{result.provider_name} vinculado como {role_label(role).lower()}.")
    suffix = "&from=providers" if from_tab else ""
    return redirect(f"{fee_url}?provider={provider_id}{suffix}")
