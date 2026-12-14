"""Tela de conferência do dia antes da execução econômica."""

from uuid import UUID

from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from maud.modules.positions.features.preview_daily_processing.handler import (
    ListDailyProcessingQueueQuery,
    PreviewDailyProcessingQuery,
    execute,
    list_queue,
)
from maud.modules.positions.models import ProcessingRun
from maud.modules.products.api import policy_currency_options, policy_option

TEMPLATE = "modules/positions/features/preview_daily_processing/page.html"


def _policy_id(raw: str) -> UUID | None:
    try:
        return UUID(raw) if raw else None
    except ValueError:
        return None


def _page(raw: str) -> int:
    try:
        return max(1, int(raw))
    except ValueError:
        return 1


@login_required
@permission_required("positions.view_closedposition", raise_exception=True)
@require_GET
def daily_processing(request: HttpRequest) -> HttpResponse:
    selected_id = _policy_id(request.GET.get("policy", ""))
    selected = policy_option(selected_id) if selected_id else None
    if selected_id is not None and selected is None:
        selected_id = None
    status = request.GET.get("status", "")
    if status not in {"", "OPEN", "CLOSED", "NOT_STARTED"}:
        status = ""
    search = request.GET.get("q", "").strip()
    currency = request.GET.get("currency", "").strip().upper()
    preview = execute(PreviewDailyProcessingQuery(selected_id)) if selected_id else None
    last_run = (
        ProcessingRun.objects.filter(policy_id=selected_id).order_by("-created_at").first()
        if selected_id
        else None
    )
    queue = (
        None
        if selected_id
        else list_queue(
            ListDailyProcessingQueueQuery(
                search=search,
                status=status,
                currency=currency,
                page=_page(request.GET.get("page", "1")),
            )
        )
    )
    query = request.GET.copy()
    query.pop("policy", None)
    query.pop("page", None)
    return render(
        request,
        TEMPLATE,
        {
            "selected_policy": selected,
            "policy_id": selected_id,
            "preview": preview,
            "last_run": last_run,
            "queue": queue,
            "search": search,
            "status": status,
            "currency": currency,
            "currencies": policy_currency_options(),
            "queue_query": query.urlencode(),
            "can_process": request.user.has_perm("positions.add_processingrun"),
        },
    )
