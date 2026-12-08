"""Ação da aba Prestadores e custos: trocar o prestador de um papel (botão Alterar).

Exige `accounts.add_policyprovider` e `accounts.change_policyprovider`. Trocado, segue para o
custo do novo prestador; recusado, volta para a aba com a mensagem.
"""

from datetime import date
from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from maud.modules.accounts.features.replace_service_provider.handler import (
    ReplaceServiceProviderCommand,
    execute,
)
from maud.modules.accounts.models import PolicyProvider
from maud.modules.accounts.screens import product_or_404
from maud.modules.providers.api import role_label
from maud.shared.errors import DomainError
from maud.shared.screens import actor_id


@login_required
@permission_required(
    ["accounts.add_policyprovider", "accounts.change_policyprovider"], raise_exception=True
)
@require_POST
def replace(request: HttpRequest, product_id: UUID, link_id: UUID) -> HttpResponse:
    product = product_or_404(product_id)
    link = PolicyProvider.objects.filter(pk=link_id).first()
    if link is None or link.policy_id != product.policy_id:
        raise Http404
    back = reverse("accounts_providers", args=[product.id])
    try:
        provider_id = UUID(request.POST.get("provider_id", ""))
        exit_date = date.fromisoformat(request.POST.get("exit_date", ""))
    except ValueError:
        messages.error(request, "Informe o novo prestador e a data de saída do atual.")
        return redirect(back)
    try:
        result = execute(
            ReplaceServiceProviderCommand(
                actor_id=actor_id(request),
                link_id=link.id,
                provider_id=provider_id,
                exit_date=exit_date,
                reason=request.POST.get("reason", ""),
            )
        )
    except DomainError as error:
        messages.error(request, error.message)
        return redirect(back)
    messages.success(
        request, f"{result.provider_name} informado como {role_label(link.role).lower()}."
    )
    fee_url = reverse("accounts_policy_fee_new", args=[product.id])
    return redirect(f"{fee_url}?provider={provider_id}&from=providers")
