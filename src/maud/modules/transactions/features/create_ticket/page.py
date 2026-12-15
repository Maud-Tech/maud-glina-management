"""Formulário web para criar boleta com uma ou duas pernas."""

from typing import Any
from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from maud.modules.products.api import policy_view
from maud.modules.transactions.domain.ticket import LegData, QuantityOrigin
from maud.modules.transactions.features.create_ticket.handler import CreateTicketCommand, execute
from maud.modules.transactions.models import PolicyProcessingState
from maud.modules.transactions.screens import FIELD_BY_CODE, TicketForm
from maud.shared.errors import DomainError

TEMPLATE = "modules/transactions/features/create_ticket/page.html"


def _policy_id(request: HttpRequest) -> UUID:
    try:
        policy_id = UUID(request.GET.get("policy", ""))
    except ValueError:
        raise Http404 from None
    if policy_view(policy_id) is None:
        raise Http404
    return policy_id


def actor_id(request: HttpRequest) -> int:
    if request.user.pk is None:
        raise Http404
    return int(request.user.pk)


def command_from_form(
    form: TicketForm, *, request: HttpRequest, policy_id: UUID
) -> CreateTicketCommand:
    data = form.cleaned_data
    legs = [
        LegData(
            account_id=UUID(data["leg_1_account"]),
            asset_id=UUID(data["leg_1_asset"]),
            quantity=data["leg_1_quantity"],
            unit_price=data["leg_1_unit_price"],
            financial_amount=data["leg_1_financial_amount"],
            quantity_origin=(
                QuantityOrigin.CALCULATED
                if data["leg_1_quantity"] is None
                else QuantityOrigin.INFORMED
            ),
        )
    ]
    if data.get("leg_2_account") and data.get("leg_2_asset"):
        legs.append(
            LegData(
                account_id=UUID(data["leg_2_account"]),
                asset_id=UUID(data["leg_2_asset"]),
                quantity=data["leg_2_quantity"],
                unit_price=data["leg_2_unit_price"],
                financial_amount=data["leg_2_financial_amount"],
                quantity_origin=(
                    QuantityOrigin.CALCULATED
                    if data["leg_2_quantity"] is None
                    else QuantityOrigin.INFORMED
                ),
            )
        )
    return CreateTicketCommand(
        actor_id=actor_id(request),
        policy_id=policy_id,
        transaction_type=data["transaction_type"],
        operation_date=data["operation_date"],
        quotation_date=data["quotation_date"],
        settlement_date=data["settlement_date"],
        policy_share_quantity=data["policy_share_quantity"],
        legs=tuple(legs),
        observation=data["observation"],
        source_provider=data["source_provider"],
        source_locator=data["source_locator"],
    )


def add_domain_error(form: TicketForm, error: DomainError) -> None:
    form.add_error(FIELD_BY_CODE.get(error.code), error.message)


def list_url(policy_id: UUID) -> str:
    return f"{reverse('transactions_list')}?policy={policy_id}"


@login_required
@permission_required("transactions.add_transactionticket", raise_exception=True)
def ticket_new(request: HttpRequest) -> HttpResponse:
    policy_id = _policy_id(request)
    state = PolicyProcessingState.objects.filter(policy_id=policy_id).first()
    can_create = bool(state and state.status == "OPEN")
    initial: dict[str, Any] = {}
    if state is not None:
        initial = {
            "operation_date": state.processing_date,
            "settlement_date": state.processing_date,
        }
    if request.method == "POST":
        form = TicketForm(request.POST, policy_id=policy_id)
        if form.is_valid():
            try:
                ticket = execute(command_from_form(form, request=request, policy_id=policy_id))
            except DomainError as error:
                add_domain_error(form, error)
            else:
                messages.success(request, "Boleta criada.")
                return redirect("transactions_detail", policy_id=policy_id, ticket_id=ticket.id)
    else:
        form = TicketForm(policy_id=policy_id, initial=initial, read_only=not can_create)
    return render(
        request,
        TEMPLATE,
        {
            "form": form,
            "policy": policy_view(policy_id),
            "state": state,
            "cancel_url": list_url(policy_id),
            "read_only": not can_create,
            "title": "Nova boleta",
            "availability_url": reverse("positions_available_position", args=[policy_id]),
            "asset_family_lock": "",
        },
        status=422 if form.errors else 200,
    )
