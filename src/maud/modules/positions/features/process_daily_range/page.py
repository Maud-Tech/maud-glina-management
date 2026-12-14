"""Ação web do processamento normal e histórico em período."""

from datetime import date
from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from maud.modules.positions.features.process_daily_range.handler import (
    ProcessDailyRangeCommand,
    execute,
)
from maud.shared.errors import DomainError, NotFoundError


@login_required
@permission_required("positions.add_processingrun", raise_exception=True)
@require_POST
def process_range(request: HttpRequest, policy_id: UUID) -> HttpResponse:
    mode = request.POST.get("mode", "NORMAL")
    try:
        if request.user.pk is None:
            raise DomainError("Usuário não identificado.", code="actor_not_found")
        target = date.fromisoformat(request.POST.get("target_date", ""))
        start = (
            date.fromisoformat(request.POST.get("start_date", "")) if mode == "REPROCESS" else None
        )
        run = execute(
            ProcessDailyRangeCommand(
                actor_id=request.user.pk,
                policy_id=policy_id,
                start_date=start,
                target_date=target,
                reason=request.POST.get("reason", ""),
            )
        )
    except (ValueError, DomainError, NotFoundError) as error:
        messages.error(request, getattr(error, "message", "Informe datas válidas."))
    else:
        if run.status == "COMPLETED":
            messages.success(request, "Período processado com sucesso.")
        else:
            messages.error(
                request,
                f"Processamento interrompido em {run.failed_date:%d/%m/%Y}: {run.error_message}",
            )
    return redirect(f"{reverse('positions_daily_processing')}?policy={policy_id}")
