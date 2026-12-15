from decimal import Decimal

import pytest

from maud.modules.transactions.domain.ticket import complete_trade_values
from maud.shared.errors import DomainError


def test_quantity_and_unit_price_calculate_financial_amount() -> None:
    result = complete_trade_values(Decimal("100"), Decimal("10.25"), None)

    assert result.financial_amount == Decimal("1025.00")
    assert result.calculated_field == "financial_amount"


def test_quantity_and_financial_amount_calculate_unit_price() -> None:
    result = complete_trade_values(Decimal("100"), None, Decimal("1025"))

    assert result.unit_price == Decimal("10.250000000000")
    assert result.calculated_field == "unit_price"


def test_unit_price_and_financial_amount_calculate_quantity() -> None:
    result = complete_trade_values(None, Decimal("10.25"), Decimal("1025"))

    assert result.quantity == Decimal("100.000000000000")
    assert result.calculated_field == "quantity"


def test_zero_value_is_not_used_as_divisor() -> None:
    result = complete_trade_values(Decimal("0"), None, Decimal("1025"))

    assert result.unit_price is None


def test_inconsistent_trade_values_are_rejected() -> None:
    with pytest.raises(DomainError) as error:
        complete_trade_values(Decimal("100"), Decimal("10.25"), Decimal("1100"))

    assert error.value.code == "ticket_financial_mismatch"
