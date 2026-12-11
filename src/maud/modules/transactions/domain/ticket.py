from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from maud.shared.errors import DomainError


class TransactionType(StrEnum):
    BUY = "BUY"
    SELL = "SELL"
    TRANSFER = "TRANSFER"
    CONTRIBUTION = "CONTRIBUTION"
    REDEMPTION = "REDEMPTION"


class ProcessingStatus(StrEnum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


@dataclass(frozen=True)
class LegData:
    account_id: UUID
    asset_id: UUID
    quantity: Decimal
    unit_price: Decimal | None = None
    financial_amount: Decimal | None = None


@dataclass(frozen=True)
class TicketData:
    transaction_type: str
    operation_date: date
    settlement_date: date
    policy_share_quantity: Decimal | None
    legs: tuple[LegData, ...]


def validate_ticket(
    data: TicketData,
    *,
    processing_date: date,
    processing_status: str,
    policy_account_ids: frozenset[UUID],
    asset_families: dict[UUID, str],
) -> TicketData:
    try:
        ticket_type = TransactionType(data.transaction_type)
    except ValueError:
        raise DomainError("Tipo de boleta desconhecido.", code="ticket_type_invalid") from None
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
            _validate_trade(data, ticket_type, asset_families)
        else:
            _validate_transfer(data)
    return data


def _validate_capital_ticket(
    data: TicketData, ticket_type: TransactionType, asset_families: dict[UUID, str]
) -> None:
    if data.policy_share_quantity is None or data.policy_share_quantity <= 0:
        raise DomainError(
            "Informe uma quantidade positiva de cotas emitidas.",
            code="ticket_policy_shares_required",
        )
    if len(data.legs) != 1 or asset_families[data.legs[0].asset_id] != "CASH":
        raise DomainError(
            "Aporte e resgate exigem uma única perna de caixa.", code="ticket_capital_cash_leg"
        )
    expected_positive = ticket_type == TransactionType.CONTRIBUTION
    if (data.legs[0].quantity > 0) != expected_positive:
        raise DomainError(
            "O sinal do caixa não corresponde à operação.", code="ticket_cash_sign_invalid"
        )


def _validate_trade(
    data: TicketData, ticket_type: TransactionType, asset_families: dict[UUID, str]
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
    asset_positive = ticket_type == TransactionType.BUY
    if (assets[0].quantity > 0) != asset_positive or (cash[0].quantity > 0) == asset_positive:
        raise DomainError(
            "O sinal das pernas não corresponde à operação.", code="ticket_trade_sign_invalid"
        )


def _validate_transfer(data: TicketData) -> None:
    if len(data.legs) != 2:
        raise DomainError("Transferência exige duas pernas.", code="ticket_transfer_legs_invalid")
    first, second = data.legs
    if (
        first.asset_id != second.asset_id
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
