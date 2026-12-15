"""Cálculo puro da apropriação diária de custos, sempre com Decimal."""

from dataclasses import dataclass
from decimal import Decimal, localcontext

ZERO = Decimal("0")
ONE = Decimal("1")
HUNDRED = Decimal("100")
FACTOR_QUANTUM = Decimal("0.000000000000000001")
AMOUNT_QUANTUM = Decimal("0.000000000001")


@dataclass(frozen=True)
class DailyCost:
    factor: Decimal
    variable_amount: Decimal
    minimum_amount: Decimal
    fixed_amount: Decimal
    accrued_amount: Decimal


def _monthly_fixed(amount: Decimal | None, period: str) -> Decimal:
    if amount is None:
        return ZERO
    divisor = {"MONTHLY": Decimal("1"), "QUARTERLY": Decimal("3"), "ANNUAL": Decimal("12")}
    return amount / divisor[period]


def calculate_daily_cost(
    *,
    base: Decimal,
    annual_rate_pct: Decimal | None,
    convention: str,
    day_count_basis: int,
    business_days_in_month: int,
    minimum_monthly: Decimal | None,
    fixed_amount: Decimal | None,
    fixed_period: str,
) -> DailyCost:
    """Calcula um dia útil; mínimo é piso do variável e fixo é somado separadamente."""
    if base < ZERO:
        raise ValueError("base must not be negative")
    if business_days_in_month <= 0:
        raise ValueError("business_days_in_month must be positive")
    rate = (annual_rate_pct or ZERO) / HUNDRED
    with localcontext() as context:
        context.prec = 50
        if convention == "EXPONENTIAL":
            factor = (ONE + rate) ** (ONE / Decimal(day_count_basis)) - ONE
        else:
            factor = rate / Decimal(day_count_basis)
        variable = base * factor
        minimum = (minimum_monthly or ZERO) / Decimal(business_days_in_month)
        fixed = _monthly_fixed(fixed_amount, fixed_period) / Decimal(business_days_in_month)
    variable = variable.quantize(AMOUNT_QUANTUM)
    minimum = minimum.quantize(AMOUNT_QUANTUM)
    fixed = fixed.quantize(AMOUNT_QUANTUM)
    return DailyCost(
        factor=factor.quantize(FACTOR_QUANTUM),
        variable_amount=variable,
        minimum_amount=minimum,
        fixed_amount=fixed,
        accrued_amount=(max(variable, minimum) + fixed).quantize(AMOUNT_QUANTUM),
    )
