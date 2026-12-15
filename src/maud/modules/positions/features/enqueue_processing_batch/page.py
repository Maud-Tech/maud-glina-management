"""Ação web da seleção múltipla na fila de processamento."""

from datetime import date
from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from maud.modules.positions.features.enqueue_processing_batch.handler import (
    EnqueueProcessingBatchCommand,
    execute,
)
from maud.shared.errors import DomainError


@login_required
@permission_required("positions.add_processingrun", raise_exception=True)
@require_POST
def enqueue_processing_batch(request: HttpRequest) -> HttpResponse:
    try:
        actor_id = int(request.user.pk or 0)
        mode = request.POST.get("mode", "NORMAL")
        if mode not in {"NORMAL", "REPROCESS", "INITIALIZE"}:
            raise DomainError("Ação de processamento inválida.", code="mode_invalid")
        policy_ids = tuple(UUID(raw) for raw in request.POST.getlist("policy_ids"))
        target = date.fromisoformat(request.POST.get("target_date", ""))
        start_raw = request.POST.get("start_date", "")
        start = date.fromisoformat(start_raw) if start_raw else None
        result = execute(
            EnqueueProcessingBatchCommand(
                actor_id,
                policy_ids,
                mode,
                target,
                start,
                request.POST.get("reason", ""),
            )
        )
    except (ValueError, DomainError) as error:
        messages.error(request, getattr(error, "message", "Informe datas válidas."))
    else:
        if result.accepted:
            verb = "inicializada(s)" if mode == "INITIALIZE" else "enfileirada(s)"
            messages.success(request, f"{result.accepted} apólice(s) {verb}.")
        for failure in result.failures[:10]:
            messages.error(request, f"{failure.policy_id}: {failure.message}")
    return redirect("positions_daily_processing")
