"""Tela de editar a conta. Exige `accounts.change_policyaccount`.

Fora do rascunho, custodiante, número e moeda vêm travados (a slice recusa de novo se mudarem).
Conta encerrada não muda.
"""

from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from maud.modules.accounts.features.open_account.page import (
    FIELD_BY_CODE,
    TEMPLATE,
    AccountForm,
    policy_note,
)
from maud.modules.accounts.features.update_account.handler import UpdateAccountCommand, execute
from maud.modules.accounts.screens import account_or_404, product_head, product_or_404
from maud.modules.products.api import policy_view
from maud.modules.providers.api import provider_names
from maud.shared.errors import DomainError
from maud.shared.screens import actor_id, add_domain_error, reason_field


class EditAccountForm(AccountForm):
    reason = reason_field()


@login_required
@permission_required("accounts.change_policyaccount", raise_exception=True)
def account_edit(request: HttpRequest, product_id: UUID, account_id: UUID) -> HttpResponse:
    product = product_or_404(product_id)
    account = account_or_404(product, account_id)
    policy = policy_view(account.policy_id)
    if policy is None:
        raise Http404
    detail_url = reverse("accounts_detail", args=[product.id, account.id])
    if account.status == "CLOSED":
        messages.error(request, "Conta encerrada não muda mais.")
        return redirect(detail_url)
    names = provider_names(
        [account.custodian_id, *([account.broker_id] if account.broker_id else [])]
    )
    keep = {"custodian_id": (str(account.custodian_id), names.get(account.custodian_id, ""))}
    if account.broker_id:
        keep["broker_id"] = (str(account.broker_id), names.get(account.broker_id, ""))
    initial = {
        name: getattr(account, name)
        for name in (
            "account_type",
            "external_id",
            "executed_by",
            "order_channel",
            "effective_from",
            "effective_until",
            "cash_account_id",
            "statement_source",
            "statement_frequency",
            "asset_identifier",
            "notes",
        )
    }
    initial["custodian_id"] = str(account.custodian_id)
    initial["broker_id"] = str(account.broker_id) if account.broker_id else ""
    initial["currency"] = account.currency_id
    keep["currency"] = (account.currency_id, account.currency_id)
    locked = account.status != "DRAFT"
    form = EditAccountForm(
        request.POST if request.method == "POST" else None, initial=initial, keep=keep
    )
    form.fields["custodian_id"].disabled = locked
    form.fields["external_id"].disabled = locked
    form.fields["currency"].disabled = locked
    if request.method == "POST" and form.is_valid():
        try:
            execute(
                UpdateAccountCommand(
                    actor_id=actor_id(request),
                    account_id=account.id,
                    custodian_id=form.cleaned_data["custodian_id"],
                    broker_id=form.cleaned_data["broker_id"],
                    currency=form.cleaned_data["currency"],
                    terms=form.terms(),
                    reason=form.cleaned_data["reason"],
                )
            )
        except DomainError as error:
            add_domain_error(form, error, FIELD_BY_CODE)
        else:
            messages.success(request, "Alterações salvas.")
            return redirect(detail_url)
    return render(
        request,
        TEMPLATE,
        {
            **product_head(product, request.user),
            "form": form,
            "policy": policy,
            "policy_validity": policy_note(policy),
            "account": account,
            "editing": True,
            "locked": locked,
        },
        status=422 if form.errors else 200,
    )
