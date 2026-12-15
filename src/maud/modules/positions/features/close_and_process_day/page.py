"""Ação web para fechar o dia calculando o resultado econômico."""

from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from maud.modules.positions.features.close_and_process_day.handler import (
    CloseAndProcessDayCommand,
    execute,
)
from maud.shared.errors import DomainError, NotFoundError


@login_required
@permission_required("positions.add_processingrun", raise_exception=True)
@require_POST
def close_and_process_day(request: HttpRequest, policy_id: UUID) -> HttpResponse:
    if request.user.pk is None:
        raise Http404
    try:
        run = execute(CloseAndProcessDayCommand(request.user.pk, policy_id))
    except (DomainError, NotFoundError) as error:
        messages.error(request, error.message)
    else:
        if run.status == "COMPLETED":
            messages.success(request, "Dia fechado, métricas calculadas e próximo útil aberto.")
        else:
            messages.error(
                request,
                f"O dia continua aberto: {run.error_message}",
            )
    return redirect(f"{reverse('transactions_list')}?policy={policy_id}")
