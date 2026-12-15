"""Apoio comum às telas de boletas: escolhas, rótulos e formulários."""

from typing import Any
from uuid import UUID

from django import forms

from maud.modules.accounts.api import policy_account_options
from maud.modules.assets.api import asset_options

DATE_FORMAT = "%Y-%m-%d"


def text_input(**attrs: Any) -> forms.TextInput:
    return forms.TextInput(attrs={"class": "in", **attrs})


def select_input() -> forms.Select:
    return forms.Select(attrs={"class": "in"})


def area_input(rows: int = 3) -> forms.Textarea:
    return forms.Textarea(attrs={"class": "in", "rows": rows})


def date_field(*, required: bool) -> forms.DateField:
    return forms.DateField(
        required=required,
        input_formats=[DATE_FORMAT],
        widget=forms.DateInput(attrs={"class": "in", "type": "date"}, format=DATE_FORMAT),
    )


USER_TICKET_TYPES = {
    "BUY": "Compra",
    "SELL": "Venda",
    "TRANSFER": "Transferência",
    "CONTRIBUTION": "Aporte",
    "REDEMPTION": "Resgate",
}
TICKET_TYPES = {**USER_TICKET_TYPES, "COST_PAYMENT": "Pagamento de custo"}


def decimal_input() -> forms.TextInput:
    return text_input(inputmode="decimal", autocomplete="off")


class TicketForm(forms.Form):
    transaction_type = forms.ChoiceField(
        choices=USER_TICKET_TYPES.items(), widget=select_input(), label="Tipo"
    )
    operation_date = date_field(required=True)
    quotation_date = date_field(required=False)
    settlement_date = date_field(required=True)
    policy_share_quantity = forms.DecimalField(
        required=False,
        max_digits=28,
        decimal_places=8,
        widget=decimal_input(),
        label="Quantidade de cotas",
    )
    observation = forms.CharField(required=False, widget=area_input(3), label="Observação")
    source_provider = forms.CharField(
        required=False, max_length=100, widget=text_input(), label="Sistema de origem"
    )
    source_locator = forms.CharField(
        required=False, max_length=200, widget=text_input(), label="Identificador na origem"
    )

    leg_1_account = forms.ChoiceField(widget=select_input(), label="Conta")
    leg_1_asset = forms.ChoiceField(widget=select_input(), label="Ativo")
    leg_1_quantity = forms.DecimalField(
        required=False,
        max_digits=30,
        decimal_places=12,
        widget=decimal_input(),
        label="Quantidade",
    )
    leg_1_unit_price = forms.DecimalField(
        required=False,
        max_digits=30,
        decimal_places=12,
        widget=decimal_input(),
        label="Preço unitário",
    )
    leg_1_financial_amount = forms.DecimalField(
        required=False,
        max_digits=20,
        decimal_places=2,
        widget=decimal_input(),
        label="Financeiro",
    )

    leg_2_account = forms.ChoiceField(required=False, widget=select_input(), label="Conta")
    leg_2_asset = forms.ChoiceField(required=False, widget=select_input(), label="Ativo")
    leg_2_quantity = forms.DecimalField(
        required=False,
        max_digits=30,
        decimal_places=12,
        widget=decimal_input(),
        label="Quantidade",
    )
    leg_2_unit_price = forms.DecimalField(
        required=False,
        max_digits=30,
        decimal_places=12,
        widget=decimal_input(),
        label="Preço unitário",
    )
    leg_2_financial_amount = forms.DecimalField(
        required=False,
        max_digits=20,
        decimal_places=2,
        widget=decimal_input(),
        label="Financeiro",
    )

    def __init__(
        self,
        *args: Any,
        policy_id: UUID,
        read_only: bool = False,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        accounts = policy_account_options(policy_id)
        assets = asset_options()
        account_choices = [
            (str(item.id), f"{item.external_id} · {item.currency} · {item.status.title()}")
            for item in accounts
        ]
        asset_choices = [
            (str(item.id), f"{item.short_name} · {item.name} · {item.currency}") for item in assets
        ]
        for name in ("leg_1_account", "leg_2_account"):
            field = self.fields[name]
            assert isinstance(field, forms.ChoiceField)
            field.choices = [("", "Selecione"), *account_choices]
        for name in ("leg_1_asset", "leg_2_asset"):
            field = self.fields[name]
            assert isinstance(field, forms.ChoiceField)
            field.choices = [("", "Selecione"), *asset_choices]
        if read_only:
            for field in self.fields.values():
                field.disabled = True

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        second = [cleaned.get("leg_2_account"), cleaned.get("leg_2_asset")]
        if any(value not in (None, "") for value in second) and not all(
            value not in (None, "") for value in second
        ):
            self.add_error("leg_2_account", "Preencha conta e ativo da segunda perna.")
        return cleaned


FIELD_BY_CODE = {
    "ticket_type_invalid": "transaction_type",
    "ticket_date_closed": "operation_date",
    "ticket_dates_invalid": "settlement_date",
    "ticket_fund_dates_invalid": "quotation_date",
    "ticket_quotation_date_required": "quotation_date",
    "ticket_quotation_date_not_allowed": "quotation_date",
    "ticket_policy_shares_invalid": "policy_share_quantity",
    "ticket_policy_shares_not_allowed": "policy_share_quantity",
    "ticket_account_wrong_policy": "leg_1_account",
    "ticket_asset_not_found": "leg_1_asset",
    "ticket_quantity_zero": "leg_1_quantity",
    "ticket_quantity_required": "leg_1_quantity",
    "ticket_fund_amount_required": "leg_1_financial_amount",
    "ticket_quantity_origin_invalid": "leg_1_quantity",
    "ticket_price_invalid": "leg_1_unit_price",
    "ticket_financial_invalid": "leg_1_financial_amount",
    "processing_not_open": "operation_date",
}
