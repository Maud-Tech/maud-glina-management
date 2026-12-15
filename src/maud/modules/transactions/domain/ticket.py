from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from uuid import UUID

from maud.shared.errors import DomainError


class TransactionType(StrEnum):
    BUY = "BUY"
    SELL = "SELL"
    TRANSFER = "TRANSFER"
    CONTRIBUTION = "CONTRIBUTION"
    REDEMPTION = "REDEMPTION"
    COST_PAYMENT = "COST_PAYMENT"


class ProcessingStatus(StrEnum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class QuantityOrigin(StrEnum):
    INFORMED = "INFORMED"
    CALCULATED = "CALCULATED"


@dataclass(frozen=True)
class LegData:
    account_id: UUID
    asset_id: UUID
    quantity: Decimal | None
    unit_price: Decimal | None = None
    financial_amount: Decimal | None = None
    quantity_origin: str = QuantityOrigin.INFORMED


@dataclass(frozen=True)
class TicketData:
    transaction_type: str
    operation_date: date
    quotation_date: date | None
    settlement_date: date
    policy_share_quantity: Decimal | None
    legs: tuple[LegData, ...]


@dataclass(frozen=True)
class TradeValues:
    quantity: Decimal | None
    unit_price: Decimal | None
    financial_amount: Decimal | None
    calculated_field: str | None


def complete_trade_values(
    quantity: Decimal | None,
    unit_price: Decimal | None,
    financial_amount: Decimal | None,
) -> TradeValues:
    """Completa o terceiro valor da negociação e confere arredondamento monetário."""
    quantity = abs(quantity) if quantity is not None else None
    unit_price = abs(unit_price) if unit_price is not None else None
    financial_amount = abs(financial_amount) if financial_amount is not None else None
    present = sum(value is not None for value in (quantity, unit_price, financial_amount))
    if present < 2:
        return TradeValues(quantity, unit_price, financial_amount, None)
    if quantity == 0 or unit_price == 0:
        return TradeValues(quantity, unit_price, financial_amount, None)
    money_step = Decimal("0.01")
    precision_step = Decimal("0.000000000001")
    if financial_amount is None and quantity is not None and unit_price is not None:
        return TradeValues(
            quantity,
            unit_price,
            (quantity * unit_price).quantize(money_step, rounding=ROUND_HALF_UP),
            "financial_amount",
        )
    if unit_price is None and quantity is not None and financial_amount is not None:
        return TradeValues(
            quantity,
            (financial_amount / quantity).quantize(precision_step, rounding=ROUND_HALF_UP),
            financial_amount,
            "unit_price",
        )
    if quantity is None and unit_price is not None and financial_amount is not None:
        return TradeValues(
            (financial_amount / unit_price).quantize(precision_step, rounding=ROUND_HALF_UP),
            unit_price,
            financial_amount,
            "quantity",
        )
    assert quantity is not None and unit_price is not None and financial_amount is not None
    expected = (quantity * unit_price).quantize(money_step, rounding=ROUND_HALF_UP)
    if abs(expected - financial_amount) > money_step:
        raise DomainError(
            "Quantidade, PU e financeiro não correspondem entre si.",
            code="ticket_financial_mismatch",
        )
    return TradeValues(quantity, unit_price, financial_amount, None)


def validate_ticket(
    data: TicketData,
    *,
    processing_date: date,
    processing_status: str,
    policy_account_ids: frozenset[UUID],
    asset_families: dict[UUID, str],
    open_ended_fund_ids: frozenset[UUID],
) -> TicketData:
    try:
        ticket_type = TransactionType(data.transaction_type)
    except ValueError:
        raise DomainError("Tipo de boleta desconhecido.", code="ticket_type_invalid") from None
    if ticket_type == TransactionType.COST_PAYMENT:
        raise DomainError(
            "Pagamento de custo só pode ser criado pela obrigação mensal.",
            code="ticket_type_internal",
        )
    if processing_status != ProcessingStatus.OPEN:
        raise DomainError(
            "Abra o processamento da apólice antes de alterar boletas.", code="processing_not_open"
        )
    if data.operation_date < processing_date:
        raise DomainError("A data da boleta já foi fechada.", code="ticket_date_closed")
    if data.settlement_date < data.operation_date:
        raise DomainError(
            "A liquidação não pode ser anterior à operação.", code="ticket_dates_invalid"
        )
    if not data.legs:
        raise DomainError("Informe pelo menos uma perna da boleta.", code="ticket_legs_required")
    if any(leg.account_id not in policy_account_ids for leg in data.legs):
        raise DomainError(
            "Todas as contas devem pertencer à apólice.", code="ticket_account_wrong_policy"
        )
    if any(leg.asset_id not in asset_families for leg in data.legs):
        raise DomainError("Ativo da boleta não encontrado.", code="ticket_asset_not_found")
    for leg in data.legs:
        if leg.quantity == 0:
            raise DomainError("Quantidade da perna não pode ser zero.", code="ticket_quantity_zero")
        try:
            QuantityOrigin(leg.quantity_origin)
        except ValueError:
            raise DomainError(
                "Origem da quantidade desconhecida.", code="ticket_quantity_origin_invalid"
            ) from None
        if leg.unit_price is not None and leg.unit_price <= 0:
            raise DomainError("Preço unitário deve ser positivo.", code="ticket_price_invalid")
        if leg.financial_amount is not None and leg.financial_amount <= 0:
            raise DomainError("Financeiro deve ser positivo.", code="ticket_financial_invalid")

    if ticket_type in {TransactionType.CONTRIBUTION, TransactionType.REDEMPTION}:
        _validate_capital_ticket(data, ticket_type, asset_families)
    else:
        if data.policy_share_quantity is not None:
            raise DomainError(
                "Quantidade de cotas emitidas vale só para aporte e resgate.",
                code="ticket_policy_shares_not_allowed",
            )
        if ticket_type in {TransactionType.BUY, TransactionType.SELL}:
            _validate_trade(data, ticket_type, asset_families, open_ended_fund_ids)
        else:
            if data.quotation_date is not None:
                raise DomainError(
                    "Transferência não possui data de cotização.",
                    code="ticket_quotation_date_not_allowed",
                )
            _validate_transfer(data)
    return data


def _validate_capital_ticket(
    data: TicketData, ticket_type: TransactionType, asset_families: dict[UUID, str]
) -> None:
    if data.policy_share_quantity is not None and data.policy_share_quantity <= 0:
        raise DomainError(
            "A quantidade de cotas deve ser positiva.",
            code="ticket_policy_shares_invalid",
        )
    if data.quotation_date is not None:
        raise DomainError(
            "Aporte e resgate da apólice usam a cota de D-1, sem data de cotização na boleta.",
            code="ticket_quotation_date_not_allowed",
        )
    if len(data.legs) != 1 or asset_families[data.legs[0].asset_id] != "CASH":
        raise DomainError(
            "Aporte e resgate exigem uma única perna de caixa.", code="ticket_capital_cash_leg"
        )
    expected_positive = ticket_type == TransactionType.CONTRIBUTION
    if data.legs[0].quantity is None:
        raise DomainError("Informe o valor do aporte ou resgate.", code="ticket_quantity_required")
    if (data.legs[0].quantity > 0) != expected_positive:
        raise DomainError(
            "O sinal do caixa não corresponde à operação.", code="ticket_cash_sign_invalid"
        )


def _validate_trade(
    data: TicketData,
    ticket_type: TransactionType,
    asset_families: dict[UUID, str],
    open_ended_fund_ids: frozenset[UUID],
) -> None:
    if len(data.legs) != 2:
        raise DomainError("Compra e venda exigem duas pernas.", code="ticket_trade_legs_invalid")
    cash = [leg for leg in data.legs if asset_families[leg.asset_id] == "CASH"]
    assets = [leg for leg in data.legs if asset_families[leg.asset_id] != "CASH"]
    if len(cash) != 1 or len(assets) != 1:
        raise DomainError(
            "Compra e venda exigem uma perna de ativo e uma de caixa.",
            code="ticket_trade_legs_invalid",
        )
    asset_leg = assets[0]
    cash_leg = cash[0]
    if asset_leg.account_id != cash_leg.account_id:
        raise DomainError(
            "A conta do ativo e da liquidação deve ser a mesma.",
            code="ticket_trade_account_mismatch",
        )
    if asset_leg.asset_id in open_ended_fund_ids:
        _validate_open_fund_trade(data, ticket_type, asset_leg, cash_leg)
        return
    if data.quotation_date is not None:
        raise DomainError(
            "Somente fundo aberto possui data de cotização.",
            code="ticket_quotation_date_not_allowed",
        )
    if asset_leg.quantity is None or cash_leg.quantity is None:
        raise DomainError("Informe a quantidade das duas pernas.", code="ticket_quantity_required")
    if asset_leg.unit_price is not None:
        completed = complete_trade_values(
            asset_leg.quantity,
            asset_leg.unit_price,
            asset_leg.financial_amount or abs(cash_leg.quantity),
        )
        if completed.financial_amount is not None and (
            abs(abs(cash_leg.quantity) - completed.financial_amount) > Decimal("0.01")
        ):
            raise DomainError(
                "O financeiro não corresponde à perna de caixa.",
                code="ticket_financial_mismatch",
            )
    asset_positive = ticket_type == TransactionType.BUY
    if (asset_leg.quantity > 0) != asset_positive or (cash_leg.quantity > 0) == asset_positive:
        raise DomainError(
            "O sinal das pernas não corresponde à operação.", code="ticket_trade_sign_invalid"
        )


def _validate_open_fund_trade(
    data: TicketData,
    ticket_type: TransactionType,
    asset_leg: LegData,
    cash_leg: LegData,
) -> None:
    if data.quotation_date is None:
        raise DomainError(
            "Informe a data de cotização do fundo.", code="ticket_quotation_date_required"
        )
    if data.quotation_date < data.operation_date:
        raise DomainError(
            "A cotização não pode ser anterior à operação.", code="ticket_fund_dates_invalid"
        )
    if ticket_type == TransactionType.BUY:
        valid_dates = data.settlement_date <= data.quotation_date
        asset_positive = asset_leg.quantity is None or asset_leg.quantity > 0
        cash_sign_valid = cash_leg.quantity is not None and cash_leg.quantity < 0
    else:
        valid_dates = data.quotation_date <= data.settlement_date
        asset_positive = asset_leg.quantity is None or asset_leg.quantity < 0
        cash_sign_valid = cash_leg.quantity is None or cash_leg.quantity > 0
    if not valid_dates:
        raise DomainError(
            "As datas de liquidação e cotização não correspondem à operação do fundo.",
            code="ticket_fund_dates_invalid",
        )
    if not asset_positive or not cash_sign_valid:
        raise DomainError(
            "O sinal das pernas não corresponde à operação.", code="ticket_trade_sign_invalid"
        )
    has_financial = any(
        value is not None
        for value in (asset_leg.financial_amount, cash_leg.financial_amount, cash_leg.quantity)
    )
    has_units = asset_leg.quantity is not None
    if not has_financial and not has_units:
        raise DomainError(
            "Informe o financeiro ou a quantidade de cotas do fundo.",
            code="ticket_fund_amount_required",
        )
    for leg in (asset_leg, cash_leg):
        expected_origin = (
            QuantityOrigin.CALCULATED if leg.quantity is None else QuantityOrigin.INFORMED
        )
        if leg.quantity_origin != expected_origin:
            raise DomainError(
                "A origem da quantidade não corresponde ao preenchimento.",
                code="ticket_quantity_origin_invalid",
            )


def _validate_transfer(data: TicketData) -> None:
    if len(data.legs) != 2:
        raise DomainError("Transferência exige duas pernas.", code="ticket_transfer_legs_invalid")
    first, second = data.legs
    if (
        first.quantity is None
        or second.quantity is None
        or first.asset_id != second.asset_id
        or first.account_id == second.account_id
        or first.quantity + second.quantity != 0
    ):
        raise DomainError(
            "Transferência exige o mesmo ativo, contas diferentes e quantidades opostas.",
            code="ticket_transfer_legs_invalid",
        )


def validate_processing_transition(
    *,
    current_date: date | None,
    current_status: str | None,
    target_date: date,
    target_status: str,
) -> None:
    try:
        status = ProcessingStatus(target_status)
    except ValueError:
        raise DomainError(
            "Estado de processamento desconhecido.", code="processing_status_invalid"
        ) from None
    if current_date is None:
        if status != ProcessingStatus.OPEN:
            raise DomainError(
                "O primeiro estado deve ser aberto.", code="processing_transition_invalid"
            )
        return
    if current_status == ProcessingStatus.OPEN:
        valid = status == ProcessingStatus.CLOSED and target_date == current_date
    else:
        valid = status == ProcessingStatus.OPEN and target_date == current_date + timedelta(days=1)
    if not valid:
        raise DomainError(
            "Use a sequência OPEN X, CLOSED X, OPEN X+1 sem pular datas.",
            code="processing_transition_invalid",
        )
