from decimal import Decimal

from maud.shared.formatting import number
from maud.shared.presentation import reset_decimal_places, set_decimal_places


def test_number_uses_the_current_display_precision() -> None:
    token = set_decimal_places(4)
    try:
        assert number(Decimal("10.123456"), 12) == "10,1235"
    finally:
        reset_decimal_places(token)
