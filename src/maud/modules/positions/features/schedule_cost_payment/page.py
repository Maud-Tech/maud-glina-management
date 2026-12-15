"""Consulta obrigações e agenda o pagamento integral."""

from datetime import date
from typing import cast
from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from maud.modules.positions.features.schedule_cost_payment.handler import (
    ScheduleCostPaymentCommand,
    execute,
)
from maud.modules.positions.models import CostPayable
from maud.modules.products.api import policy_options
from maud.modules.providers.api import provider_names
from maud.shared.errors import DomainError
from maud.shared.formatting import day, money

TEMPLATE = "modules/positions/features/schedule_cost_payment/page.html"


def _uuid(raw: str) -> UUID | None:
    try:
        return UUID(raw) if raw else None
    except ValueError:
        return None


@login_required
@permission_required("positions.view_costpayable", raise_exception=True)
@require_http_methods(["GET", "POST"])
def cost_payments(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        if not request.user.has_perm("positions.change_costpayable"):
            return HttpResponse(status=403)
        payable_id = _uuid(request.POST.get("payable_id", ""))
        try:
            settlement_date = date.fromisoformat(request.POST.get("settlement_date", ""))
            if payable_id is None:
                raise ValueError
            execute(
                ScheduleCostPaymentCommand(cast(int, request.user.id), payable_id, settlement_date)
            )
            messages.success(request, "Pagamento de custo agendado.")
        except (ValueError, DomainError) as error:
            messages.error(request, getattr(error, "message", "Informe uma data válida."))
        policy = request.POST.get("policy", "")
        url = reverse("positions_cost_payments")
        return redirect(f"{url}?policy={policy}" if policy else url)

    policies = policy_options()
    policy_id = _uuid(request.GET.get("policy", ""))
    if policy_id not in {item.id for item in policies}:
        policy_id = policies[0].id if policies else None
    payables = list(
        CostPayable.objects.filter(policy_id=policy_id)
        .select_related("payment_account")
        .order_by("-competence_end", "provider_id")
        if policy_id
        else []
    )
    names = provider_names([item.provider_id for item in payables])
    rows = [
        {
            "id": item.id,
            "provider": names.get(item.provider_id, "Prestador"),
            "competence": f"{day(item.competence_start)} a {day(item.competence_end)}",
            "currency": item.currency,
            "amount": money(item.currency, item.amount),
            "account": item.payment_account.external_id,
            "status": "Pago"
            if item.paid_at
            else "Agendado"
            if item.payment_ticket_id
            else "Aberto",
            "scheduled_for": day(item.payment_scheduled_for),
            "can_schedule": item.payment_ticket_id is None and item.paid_at is None,
        }
        for item in payables
    ]
    return render(
        request,
        TEMPLATE,
        {
            "policies": policies,
            "policy_id": policy_id,
            "rows": rows,
            "can_change": request.user.has_perm("positions.change_costpayable"),
        },
    )
