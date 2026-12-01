"""Tela de abrir conta na apólice do produto. Exige `accounts.add_policyaccount`.

O formulário daqui também serve à edição (`update_account/page.py`).
"""

from typing import Any
from uuid import UUID

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from maud.modules.accounts.domain.account import AccountTerms
from maud.modules.accounts.features.open_account.handler import OpenAccountCommand, execute
from maud.modules.accounts.models import PolicyAccount
from maud.modules.accounts.screens import product_head, product_or_404
from maud.modules.entities.api import reference_queryset
from maud.modules.products.api import PolicyView, policy_view
from maud.modules.providers.api import BROKER, CUSTODIAN, provider_choices
from maud.shared.clock import get_clock
from maud.shared.errors import DomainError
from maud.shared.formatting import day
from maud.shared.screens import (
    actor_id,
    add_domain_error,
    area_input,
    date_field,
    select_input,
    set_choices,
    text_input,
)

TEMPLATE = "modules/accounts/features/open_account/page.html"
FIELD_BY_CODE = {
    "account_external_id_required": "external_id",
    "account_external_id_too_long": "external_id",
    "account_external_id_taken": "external_id",
    "account_identity_locked": "external_id",
    "account_dates_invalid": "effective_until",
    "account_outside_policy_validity": "effective_from",
    "account_broker_required": "broker_id",
    "provider_role_missing": "custodian_id",
    "provider_archived": "custodian_id",
    "provider_not_found": "custodian_id",
    "account_currency_invalid": "currency",
}


class AccountForm(forms.Form):
    account_type = forms.ChoiceField(choices=PolicyAccount.TYPES, widget=select_input())
    external_id = forms.CharField(max_length=100, widget=text_input(autocomplete="off"))
    custodian_id = forms.TypedChoiceField(coerce=UUID, widget=select_input())
    currency = forms.ChoiceField(widget=select_input())
    executed_by = forms.ChoiceField(choices=PolicyAccount.EXECUTORS)
    broker_id = forms.TypedChoiceField(
        coerce=UUID, required=False, empty_value=None, widget=select_input()
    )
    order_channel = forms.ChoiceField(choices=PolicyAccount.CHANNELS, widget=select_input())
    effective_from = date_field(required=True)
    effective_until = date_field()
    cash_account_id = forms.CharField(max_length=100, required=False, widget=text_input())
    statement_source = forms.ChoiceField(choices=PolicyAccount.SOURCES, widget=select_input())
    statement_frequency = forms.ChoiceField(
        choices=PolicyAccount.FREQUENCIES, widget=select_input()
    )
    asset_identifier = forms.ChoiceField(choices=PolicyAccount.IDENTIFIERS, widget=select_input())
    notes = forms.CharField(required=False, widget=area_input())

    def __init__(self, *args: Any, keep: dict[str, tuple[str, str]] | None = None, **kwargs: Any):
        """`keep`: prestador já escolhido que deve continuar na lista (ex.: arquivado depois)."""
        super().__init__(*args, **kwargs)
        keep = keep or {}
        custodians = provider_choices(CUSTODIAN)
        brokers = provider_choices(BROKER)
        for name, options in (("custodian_id", custodians), ("broker_id", brokers)):
            if name in keep and keep[name] not in options:
                options.append(keep[name])
        set_choices(self, "custodian_id", [("", "Escolha o custodiante"), *custodians])
        set_choices(self, "broker_id", [("", "Sem corretora"), *brokers])
        currencies = [
            (row["code"], f"{row['code']} · {row['name']}")
            for row in reference_queryset("currency").filter(active=True).values("code", "name")
        ]
        if "currency" in keep and keep["currency"][0] not in dict(currencies):
            currencies.append(keep["currency"])
        set_choices(self, "currency", currencies)

    def terms(self) -> AccountTerms:
        data = self.cleaned_data
        return AccountTerms(
            account_type=data["account_type"],
            external_id=data["external_id"],
            executed_by=data["executed_by"],
            order_channel=data["order_channel"],
            effective_from=data["effective_from"],
            effective_until=data["effective_until"],
            cash_account_id=data["cash_account_id"],
            statement_source=data["statement_source"],
            statement_frequency=data["statement_frequency"],
            asset_identifier=data["asset_identifier"],
            notes=data["notes"],
        )


def policy_note(policy: PolicyView) -> str:
    until = day(policy.effective_until) if policy.effective_until else "sem data final"
    return f"{day(policy.effective_from)} a {until}"


@login_required
@permission_required("accounts.add_policyaccount", raise_exception=True)
def account_new(request: HttpRequest, product_id: UUID) -> HttpResponse:
    product = product_or_404(product_id)
    policy = policy_view(product.policy_id) if product.policy_id else None
    if policy is None:
        messages.error(request, "Cadastre a apólice antes de abrir contas.")
        return redirect(reverse("accounts_product", args=[product.id]))
    initial = {
        "account_type": "CUSTODY",
        "executed_by": "CUSTODIAN",
        "order_channel": "SWIFT",
        "statement_source": "SWIFT_MT535",
        "statement_frequency": "DAILY",
        "asset_identifier": "ISIN",
        "effective_from": max(policy.effective_from, get_clock().now().date()),
        "currency": policy.currency,
    }
    form = AccountForm(request.POST if request.method == "POST" else None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            account = execute(
                OpenAccountCommand(
                    actor_id=actor_id(request),
                    policy_id=policy.id,
                    custodian_id=form.cleaned_data["custodian_id"],
                    broker_id=form.cleaned_data["broker_id"],
                    currency=form.cleaned_data["currency"],
                    terms=form.terms(),
                )
            )
        except DomainError as error:
            add_domain_error(form, error, FIELD_BY_CODE)
        else:
            messages.success(request, f"Conta {account.external_id} aberta em rascunho.")
            return redirect(reverse("accounts_detail", args=[product.id, account.id]))
    return render(
        request,
        TEMPLATE,
        {
            **product_head(product, request.user),
            "form": form,
            "policy": policy,
            "policy_validity": policy_note(policy),
            "editing": False,
            "locked": False,
        },
        status=422 if form.errors else 200,
    )
