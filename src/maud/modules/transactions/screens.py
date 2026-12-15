"""Apoio comum às telas de boletas: escolhas, rótulos e formulários."""

from typing import Any
from uuid import UUID

from django import forms

from maud.modules.accounts.api import policy_account_options
from maud.modules.assets.api import asset_options, asset_views, cash_asset_id
from maud.modules.transactions.domain.ticket import complete_trade_values
from maud.shared.errors import DomainError

DATE_FORMAT = "%Y-%m-%d"


def text_input(**attrs: Any) -> forms.TextInput:
    return forms.TextInput(attrs={"class": "in", **attrs})


def select_input(**attrs: Any) -> forms.Select:
    return forms.Select(attrs={"class": "in", **attrs})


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
        choices=USER_TICKET_TYPES.items(),
        widget=forms.HiddenInput(attrs={"data-ticket-type": ""}),
        label="Tipo",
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
    leg_1_asset = forms.ChoiceField(widget=select_input(data_ticket_asset=""), label="Ativo")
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
        asset_family_lock: str = "",
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.asset_family_lock = asset_family_lock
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
        ticket_type = cleaned.get("transaction_type")
        raw_asset_id = cleaned.get("leg_1_asset")
        if ticket_type in {"BUY", "SELL", "TRANSFER"} and raw_asset_id:
            try:
                asset_id = UUID(raw_asset_id)
            except ValueError:
                return cleaned
            selected = asset_views({asset_id}).get(asset_id)
            if selected is None:
                self.add_error("leg_1_asset", "Ativo não encontrado.")
                return cleaned
            if self.asset_family_lock and selected.family != self.asset_family_lock:
                self.add_error(
                    "leg_1_asset",
                    "Para mudar a família do ativo, exclua a boleta e crie outra.",
                )
                return cleaned
            if ticket_type == "TRANSFER":
                quantity = cleaned.get("leg_1_quantity")
                if quantity is not None:
                    cleaned["leg_1_quantity"] = abs(quantity)
                    cleaned["leg_2_quantity"] = -abs(quantity)
                cleaned["leg_2_asset"] = raw_asset_id
                cleaned["leg_1_unit_price"] = None
                cleaned["leg_2_unit_price"] = None
                cleaned["leg_1_financial_amount"] = None
                cleaned["leg_2_financial_amount"] = None
                cleaned["quotation_date"] = None
            elif selected.family == "CASH":
                self.add_error("leg_1_asset", "Selecione um ativo diferente de caixa.")
            else:
                financial = cleaned.get("leg_1_financial_amount")
                if financial is None and cleaned.get("leg_2_quantity") is not None:
                    financial = abs(cleaned["leg_2_quantity"])
                quantity = cleaned.get("leg_1_quantity")
                unit_price = cleaned.get("leg_1_unit_price")
                if not selected.is_open_ended_fund:
                    try:
                        values = complete_trade_values(quantity, unit_price, financial)
                    except DomainError as error:
                        self.add_error("leg_1_financial_amount", error.message)
                    else:
                        quantity = values.quantity
                        unit_price = values.unit_price
                        financial = values.financial_amount
                    cleaned["quotation_date"] = None
                cleaned["leg_1_quantity"] = (
                    None
                    if quantity is None
                    else abs(quantity) * (1 if ticket_type == "BUY" else -1)
                )
                cleaned["leg_1_unit_price"] = unit_price
                cleaned["leg_1_financial_amount"] = financial
                cash_id = cash_asset_id(selected.currency)
                if cash_id is None:
                    self.add_error(
                        "leg_1_asset", "Cadastre o ativo de caixa da moeda antes de boletar."
                    )
                else:
                    cleaned["leg_2_asset"] = str(cash_id)
                    cleaned["leg_2_quantity"] = (
                        None
                        if financial is None
                        else abs(financial) * (-1 if ticket_type == "BUY" else 1)
                    )
                    cleaned["leg_2_unit_price"] = None
                    cleaned["leg_2_financial_amount"] = financial
                if not cleaned.get("leg_2_account"):
                    self.add_error("leg_2_account", "Informe a conta de liquidação.")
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
    "ticket_financial_mismatch": "leg_1_financial_amount",
    "processing_not_open": "operation_date",
}
