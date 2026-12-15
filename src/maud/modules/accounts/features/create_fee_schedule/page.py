"""Tela de versão nova do custo de um prestador da conta ou da apólice.

`?provider=<id>` escolhe quem cobra; sem ele, o custodiante (conta) ou a seguradora (apólice).
Prestador que não está ligado à dona dá 404. Exige `accounts.add_feeschedule`.
Vem preenchida com a versão anterior do mesmo prestador; o que mudar aparece com o valor anterior
riscado. Um exemplo mostra o custo de um dia nas duas convenções.
"""

from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from maud.modules.accounts.display import daily_example, rate
from maud.modules.accounts.domain.fees import FeeTerms
from maud.modules.accounts.features.create_fee_schedule.handler import (
    CreateFeeScheduleCommand,
    execute,
)
from maud.modules.accounts.models import FeeSchedule, PolicyAccount
from maud.modules.accounts.queries import latest_fee
from maud.modules.accounts.roles import account_payers, policy_linked_payers
from maud.modules.accounts.screens import account_or_404, product_or_404
from maud.modules.entities.api import reference_queryset
from maud.modules.products.api import ProductView, policy_view
from maud.modules.providers.api import insurer_provider_id, provider_names
from maud.shared.clock import get_clock
from maud.shared.errors import DomainError
from maud.shared.formatting import day, money, number, parse_decimal, trimmed
from maud.shared.screens import (
    actor_id,
    add_domain_error,
    area_input,
    date_field,
    number_input,
    select_input,
)

TEMPLATE = "modules/accounts/features/create_fee_schedule/page.html"
FIELD_BY_CODE = {
    "fee_rate_invalid": "variable_rate_pct",
    "fee_minimum_requires_variable": "minimum_amount",
    "fee_day_count_invalid": "day_count_basis",
    "fee_effective_date_not_after_previous": "effective_from",
    "fee_reason_required": "reason",
    "fee_accrual_day_invalid": "accrual_day_of_month",
}
DECIMALS = ("minimum_amount", "fixed_amount", "variable_rate_pct")


class FeeForm(forms.Form):
    minimum_amount = forms.CharField(required=False, widget=number_input())
    variable_rate_pct = forms.CharField(required=False, widget=number_input())
    fixed_amount = forms.CharField(required=False, widget=number_input())
    fixed_period = forms.ChoiceField(choices=FeeSchedule.PERIODS, widget=select_input())
    rate_convention = forms.ChoiceField(choices=FeeSchedule.CONVENTIONS)
    day_count_basis = forms.TypedChoiceField(
        choices=[("252", "252"), ("360", "360"), ("365", "365")], coerce=int
    )
    calculation_base = forms.ChoiceField(choices=FeeSchedule.BASES, widget=select_input())
    # Compatibilidade com clientes antigos. A tela nova não exibe: o motor sempre apropria
    # diariamente e consolida mensalmente (ADR 0018).
    accrual_frequency = forms.ChoiceField(choices=FeeSchedule.ACCRUALS, required=False)
    accrual_day_of_month = forms.IntegerField(required=False, min_value=1, max_value=31)
    billing_frequency = forms.ChoiceField(choices=FeeSchedule.PERIODS, required=False)
    prorate_partial_periods = forms.BooleanField(required=False)
    effective_from = date_field(required=True)
    reason = forms.CharField(required=False, max_length=2000, widget=area_input())

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        for name in DECIMALS:
            try:
                data[name] = parse_decimal(data.get(name) or "")
            except ValueError:
                self.add_error(name, "Use só números (ex.: 0,08).")
        data["accrual_frequency"] = data.get("accrual_frequency") or "DAILY"
        data["billing_frequency"] = data.get("billing_frequency") or "MONTHLY"
        return data

    def terms(self) -> FeeTerms:
        data = self.cleaned_data
        return FeeTerms(
            minimum_amount=data["minimum_amount"],
            fixed_amount=data["fixed_amount"],
            fixed_period=data["fixed_period"],
            variable_rate_pct=data["variable_rate_pct"],
            rate_convention=data["rate_convention"],
            day_count_basis=data["day_count_basis"],
            calculation_base=data["calculation_base"],
            accrual_frequency=data["accrual_frequency"],
            billing_frequency=data["billing_frequency"],
            prorate_partial_periods=data["prorate_partial_periods"],
            accrual_day_of_month=data["accrual_day_of_month"],
        )


def initial_from(previous: FeeSchedule | None) -> dict[str, Any]:
    today = get_clock().now().date()
    if previous is None:
        return {
            "fixed_period": "MONTHLY",
            "rate_convention": "LINEAR",
            "day_count_basis": "252",
            "calculation_base": "MARKET_VALUE",
            "accrual_frequency": "DAILY",
            "billing_frequency": "MONTHLY",
            "prorate_partial_periods": True,
            "effective_from": today,
        }
    return {
        "minimum_amount": number(previous.minimum_amount) if previous.minimum_amount else "",
        "variable_rate_pct": trimmed(previous.variable_rate_pct),
        "fixed_amount": number(previous.fixed_amount) if previous.fixed_amount else "",
        "fixed_period": previous.fixed_period,
        "rate_convention": previous.rate_convention,
        "day_count_basis": str(previous.day_count_basis),
        "calculation_base": previous.calculation_base,
        "accrual_frequency": previous.accrual_frequency,
        "billing_frequency": previous.billing_frequency,
        "prorate_partial_periods": previous.prorate_partial_periods,
        "accrual_day_of_month": previous.accrual_day_of_month or "",
        "effective_from": max(today, previous.effective_from + timedelta(days=1)),
    }


def previous_values(previous: FeeSchedule | None) -> dict[str, str]:
    if previous is None:
        return {}
    currency = previous.currency_id
    values = {
        "minimum_amount": (previous.minimum_amount, money(currency, previous.minimum_amount)),
        "variable_rate_pct": (previous.variable_rate_pct, rate(previous.variable_rate_pct)),
        "fixed_amount": (previous.fixed_amount, money(currency, previous.fixed_amount)),
    }
    return {name: text for name, (raw, text) in values.items() if raw is not None}


def fee_page(
    request: HttpRequest, product: ProductView, account: PolicyAccount | None
) -> HttpResponse:
    if product.policy_id is None:
        raise Http404
    policy = policy_view(product.policy_id)
    if policy is None:
        raise Http404
    asked = request.GET.get("provider") or None
    try:
        asked_id = UUID(asked) if asked else None
    except ValueError:
        raise Http404 from None
    if account is not None:
        back = reverse("accounts_detail", args=[product.id, account.id])
        provider_id: UUID | None = asked_id or account.custodian_id
        if provider_id not in account_payers(account):
            raise Http404
        payer = provider_names([provider_id]).get(provider_id, "") if provider_id else ""
        owner_text = f"Custo de {payer} na conta {account.external_id}."
        currency = account.currency_id
    else:
        back = reverse("accounts_product", args=[product.id])
        insurer = insurer_provider_id(policy.insurer_entity_id)
        if asked_id is None or asked_id == insurer:
            provider_id, asked_id = insurer, None
            payer = (
                reference_queryset("entity")
                .filter(pk=policy.insurer_entity_id)
                .values_list("display_name", flat=True)
                .first()
                or ""
            )
        elif asked_id in policy_linked_payers(policy.id):
            provider_id = asked_id
            payer = provider_names([asked_id]).get(asked_id, "")
        else:
            raise Http404
        owner_text = f"Custo de {payer} sobre a apólice {policy.policy_number}."
        currency = policy.currency
    previous = (
        latest_fee(
            policy_id=None if account else policy.id,
            account_id=account.id if account else None,
            provider_id=provider_id,
        )
        if provider_id
        else None
    )
    version = previous.version + 1 if previous else 1
    initial = initial_from(previous)
    if request.GET.get("from") == "providers":
        back = reverse("accounts_providers", args=[product.id])
    form = FeeForm(request.POST if request.method == "POST" else None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            fee = execute(
                CreateFeeScheduleCommand(
                    actor_id=actor_id(request),
                    effective_from=form.cleaned_data["effective_from"],
                    terms=form.terms(),
                    policy_id=None if account else policy.id,
                    account_id=account.id if account else None,
                    provider_id=asked_id,
                    reason=form.cleaned_data["reason"],
                )
            )
        except DomainError as error:
            add_domain_error(form, error, FIELD_BY_CODE)
        else:
            messages.success(
                request, f"Custo v{fee.version} salvo. Vale a partir de {day(fee.effective_from)}."
            )
            return redirect(back)
    source = form.data if form.is_bound else initial
    try:
        example_rate = parse_decimal(str(source.get("variable_rate_pct") or ""))
    except ValueError:
        example_rate = None
    basis = int(str(source.get("day_count_basis") or "252"))
    return render(
        request,
        TEMPLATE,
        {
            "product": product,
            "account": account,
            "policy": policy,
            "form": form,
            "version": version,
            "previous": previous,
            "owner_text": owner_text,
            "payer": payer,
            "currency": currency,
            "back": back,
            "was": previous_values(previous),
            "was_label": f"v{previous.version}" if previous else "",
            "example": daily_example(
                example_rate if isinstance(example_rate, Decimal) else None, basis, currency
            ),
        },
        status=422 if form.errors else 200,
    )


@login_required
@permission_required("accounts.add_feeschedule", raise_exception=True)
def account_fee_new(request: HttpRequest, product_id: UUID, account_id: UUID) -> HttpResponse:
    product = product_or_404(product_id)
    return fee_page(request, product, account_or_404(product, account_id))


@login_required
@permission_required("accounts.add_feeschedule", raise_exception=True)
def policy_fee_new(request: HttpRequest, product_id: UUID) -> HttpResponse:
    return fee_page(request, product_or_404(product_id), None)
