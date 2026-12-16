"""Regras puras do MVP de rendas brutas de eventos de ativos."""

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

SUPPORTED_CASH_INCOME_TYPES = frozenset(
    {
        "DIVIDEND",
        "INTEREST",
        "COUPON",
        "INTEREST_ON_EQUITY",
        "PREMIUM",
        "FUND_DISTRIBUTION",
    }
)


@dataclass(frozen=True)
class EligibleLot:
    sequence: str
    open_date: str
    open_price: Decimal | None
    quantity: Decimal


@dataclass(frozen=True)
class EventAllocation:
    sequence: str
    open_date: str
    open_price: Decimal | None
    quantity: Decimal
    amount: Decimal


def allocate_cash_income(
    lots: tuple[EligibleLot, ...], amount_per_unit: Decimal, decimal_places: int
) -> tuple[EventAllocation, ...]:
    """Trunca o total e entrega o resíduo ao último lote em ordem estável."""
    if amount_per_unit <= 0:
        raise ValueError("amount_per_unit must be positive")
    eligible = tuple(
        sorted(
            (lot for lot in lots if lot.quantity > 0), key=lambda lot: (lot.open_date, lot.sequence)
        )
    )
    if not eligible:
        return ()
    quantum = Decimal(1).scaleb(-decimal_places)
    total = sum((lot.quantity * amount_per_unit for lot in eligible), Decimal("0")).quantize(
        quantum, rounding=ROUND_DOWN
    )
    amounts = [
        (lot.quantity * amount_per_unit).quantize(quantum, rounding=ROUND_DOWN) for lot in eligible
    ]
    amounts[-1] += total - sum(amounts, Decimal("0"))
    return tuple(
        EventAllocation(
            sequence=lot.sequence,
            open_date=lot.open_date,
            open_price=lot.open_price,
            quantity=lot.quantity,
            amount=amount,
        )
        for lot, amount in zip(eligible, amounts, strict=True)
    )
