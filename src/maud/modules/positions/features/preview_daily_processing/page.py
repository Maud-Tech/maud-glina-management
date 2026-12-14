"""Tela de conferência do dia antes da execução econômica."""

from uuid import UUID

from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from maud.modules.positions.features.preview_daily_processing.handler import (
    PreviewDailyProcessingQuery,
    execute,
)
from maud.modules.products.api import policy_options

TEMPLATE = "modules/positions/features/preview_daily_processing/page.html"


def _policy_id(raw: str, valid_ids: set[UUID]) -> UUID | None:
    try:
        selected = UUID(raw)
    except ValueError:
        return None
    return selected if selected in valid_ids else None


@login_required
@permission_required("positions.view_closedposition", raise_exception=True)
@require_GET
def daily_processing(request: HttpRequest) -> HttpResponse:
    policies = policy_options()
    valid_ids = {item.id for item in policies}
    selected_id = _policy_id(request.GET.get("policy", ""), valid_ids)
    if selected_id is None and policies:
        selected_id = policies[0].id
    selected = next((item for item in policies if item.id == selected_id), None)
    preview = execute(PreviewDailyProcessingQuery(selected_id)) if selected_id else None
    return render(
        request,
        TEMPLATE,
        {
            "policies": policies,
            "selected_policy": selected,
            "policy_id": selected_id,
            "preview": preview,
            "can_process": False,
        },
    )
