"""Ação web para abrir ou fechar o dia corrente de uma apólice."""

from datetime import date, timedelta
from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from maud.modules.transactions.features.change_processing_state.handler import (
    ChangeProcessingStateCommand,
    execute,
)
from maud.modules.transactions.models import PolicyProcessingState
from maud.shared.clock import get_clock
from maud.shared.errors import DomainError


def _list_url(policy_id: UUID) -> str:
    return f"{reverse('transactions_list')}?policy={policy_id}"


@login_required
@permission_required("transactions.change_policyprocessingstate", raise_exception=True)
@require_POST
def processing_state(request: HttpRequest, policy_id: UUID) -> HttpResponse:
    state = PolicyProcessingState.objects.filter(policy_id=policy_id).first()
    action = request.POST.get("action")
    if action == "close" and state is not None:
        target_date, target_status = state.processing_date, "CLOSED"
    elif action == "open" and state is not None:
        target_date, target_status = state.processing_date + timedelta(days=1), "OPEN"
    elif action == "open":
        try:
            target_date = date.fromisoformat(request.POST.get("processing_date", ""))
        except ValueError:
            target_date = get_clock().now().date()
        target_status = "OPEN"
    else:
        raise Http404
    actor = request.user.pk
    if actor is None:
        raise Http404
    try:
        execute(
            ChangeProcessingStateCommand(
                actor_id=int(actor),
                policy_id=policy_id,
                processing_date=target_date,
                status=target_status,
            )
        )
    except DomainError as error:
        messages.error(request, error.message)
    else:
        messages.success(
            request,
            "Dia fechado." if target_status == "CLOSED" else "Dia de processamento aberto.",
        )
    return redirect(_list_url(policy_id))
