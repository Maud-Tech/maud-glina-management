"""Ação das telas da apólice e da conta: desvincular um prestador.

Exige `accounts.change_servicelink`. Volta para a tela de onde veio (conta ou apólice).
"""

from datetime import date
from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from maud.modules.accounts.features.unlink_service_provider.handler import (
    UnlinkServiceProviderCommand,
    execute,
)
from maud.modules.accounts.models import ServiceLink
from maud.modules.accounts.screens import product_or_404
from maud.shared.errors import DomainError
from maud.shared.screens import actor_id


@login_required
@permission_required("accounts.change_servicelink", raise_exception=True)
@require_POST
def unlink(request: HttpRequest, product_id: UUID, link_id: UUID) -> HttpResponse:
    product = product_or_404(product_id)
    link = ServiceLink.objects.filter(pk=link_id).first()
    if link is None or link.policy_id != product.policy_id:
        raise Http404
    back = (
        reverse("accounts_detail", args=[product.id, link.account_id])
        if link.account_id
        else reverse("accounts_product", args=[product.id])
    )
    try:
        exit_date = date.fromisoformat(request.POST.get("exit_date", ""))
    except ValueError:
        messages.error(request, "Informe a data de saída do prestador.")
        return redirect(back)
    try:
        execute(
            UnlinkServiceProviderCommand(
                actor_id=actor_id(request),
                link_id=link.id,
                exit_date=exit_date,
                reason=request.POST.get("reason", ""),
            )
        )
    except DomainError as error:
        messages.error(request, error.message)
    else:
        messages.success(request, "Prestador desvinculado. O custo dele fica no histórico.")
    return redirect(back)
