"""Detalhe e edição web de uma boleta; dias fechados ficam somente para consulta."""

from typing import Any
from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from maud.modules.assets.api import asset_views
from maud.modules.products.api import policy_view
from maud.modules.transactions.domain.ticket import LegData, QuantityOrigin
from maud.modules.transactions.features.create_ticket.page import (
    TEMPLATE,
    actor_id,
    add_domain_error,
    list_url,
)
from maud.modules.transactions.features.get_ticket.handler import GetTicketQuery
from maud.modules.transactions.features.get_ticket.handler import execute as get_ticket
from maud.modules.transactions.features.update_ticket.handler import UpdateTicketCommand
from maud.modules.transactions.features.update_ticket.handler import execute as update_ticket
from maud.modules.transactions.models import PolicyProcessingState
from maud.modules.transactions.screens import TicketForm
from maud.shared.errors import DomainError, NotFoundError


def _ticket_or_404(ticket_id: UUID) -> Any:
    try:
        return get_ticket(GetTicketQuery(ticket_id=ticket_id))
    except NotFoundError:
        raise Http404 from None


def _initial(ticket: Any) -> dict[str, Any]:
    initial = {
        "transaction_type": ticket.transaction_type,
        "operation_date": ticket.operation_date,
        "quotation_date": ticket.quotation_date,
        "settlement_date": ticket.settlement_date,
        "policy_share_quantity": ticket.policy_share_quantity,
        "observation": ticket.observation,
        "source_provider": ticket.source_provider,
        "source_locator": ticket.source_locator,
    }
    for index, leg in enumerate(ticket.legs, start=1):
        initial.update(
            {
                f"leg_{index}_account": str(leg.account_id),
                f"leg_{index}_asset": str(leg.asset_id),
                f"leg_{index}_quantity": leg.quantity,
                f"leg_{index}_unit_price": leg.unit_price,
                f"leg_{index}_financial_amount": leg.financial_amount,
            }
        )
    return initial


def _command(form: TicketForm, request: HttpRequest, ticket: Any) -> UpdateTicketCommand:
    data = form.cleaned_data
    legs = [
        LegData(
            UUID(data["leg_1_account"]),
            UUID(data["leg_1_asset"]),
            data["leg_1_quantity"],
            data["leg_1_unit_price"],
            data["leg_1_financial_amount"],
            QuantityOrigin.CALCULATED
            if data["leg_1_quantity"] is None
            else QuantityOrigin.INFORMED,
        )
    ]
    if data.get("leg_2_account") and data.get("leg_2_asset"):
        legs.append(
            LegData(
                UUID(data["leg_2_account"]),
                UUID(data["leg_2_asset"]),
                data["leg_2_quantity"],
                data["leg_2_unit_price"],
                data["leg_2_financial_amount"],
                QuantityOrigin.CALCULATED
                if data["leg_2_quantity"] is None
                else QuantityOrigin.INFORMED,
            )
        )
    return UpdateTicketCommand(
        actor_id=actor_id(request),
        ticket_id=ticket.id,
        policy_id=ticket.policy_id,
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


@login_required
@permission_required("transactions.view_transactionticket", raise_exception=True)
def ticket_detail(request: HttpRequest, policy_id: UUID, ticket_id: UUID) -> HttpResponse:
    ticket = _ticket_or_404(ticket_id)
    if ticket.policy_id != policy_id:
        raise Http404
    state = PolicyProcessingState.objects.filter(policy_id=ticket.policy_id).first()
    editable_day = bool(
        state and state.status == "OPEN" and ticket.operation_date >= state.processing_date
    )
    can_edit = editable_day and request.user.has_perm("transactions.change_transactionticket")
    assets = asset_views({leg.asset_id for leg in ticket.legs})
    primary_asset = next(
        (assets[leg.asset_id] for leg in ticket.legs if assets[leg.asset_id].family != "CASH"),
        assets[ticket.legs[0].asset_id],
    )
    asset_family_lock = primary_asset.family
    if request.method == "POST" and not can_edit:
        raise PermissionDenied
    if request.method == "POST":
        form = TicketForm(
            request.POST,
            policy_id=ticket.policy_id,
            asset_family_lock=asset_family_lock,
        )
        if form.is_valid():
            try:
                ticket = update_ticket(_command(form, request, ticket))
            except DomainError as error:
                add_domain_error(form, error)
            else:
                messages.success(request, "Boleta atualizada.")
                return redirect("transactions_detail", policy_id=policy_id, ticket_id=ticket.id)
    else:
        form = TicketForm(
            policy_id=ticket.policy_id,
            initial=_initial(ticket),
            read_only=not can_edit,
            asset_family_lock=asset_family_lock,
        )
    return render(
        request,
        TEMPLATE,
        {
            "form": form,
            "policy": policy_view(ticket.policy_id),
            "state": state,
            "ticket": ticket,
            "cancel_url": list_url(ticket.policy_id),
            "read_only": not can_edit,
            "title": "Boleta",
            "availability_url": reverse("positions_available_position", args=[ticket.policy_id]),
            "asset_family_lock": asset_family_lock,
        },
        status=422 if form.errors else 200,
    )
