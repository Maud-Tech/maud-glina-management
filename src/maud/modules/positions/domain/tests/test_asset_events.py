from decimal import Decimal

from maud.modules.positions.domain.asset_events import EligibleLot, allocate_cash_income


def test_ev16_rounding_residual_is_allocated_deterministically() -> None:
    lots = tuple(
        EligibleLot(str(index), f"2026-12-{index:02d}", Decimal("40"), Decimal("1"))
        for index in (1, 2, 3)
    )

    result = allocate_cash_income(lots, Decimal("0.335"), 2)

    assert [item.amount for item in result] == [Decimal("0.33"), Decimal("0.33"), Decimal("0.34")]
    assert sum((item.amount for item in result), Decimal("0")) == Decimal("1.00")


def test_rounding_residual_is_not_moved_between_accounts() -> None:
    first = allocate_cash_income(
        (EligibleLot("1", "2026-12-01", Decimal("40"), Decimal("1")),),
        Decimal("0.335"),
        2,
    )
    second = allocate_cash_income(
        (EligibleLot("2", "2026-12-02", Decimal("40"), Decimal("1")),),
        Decimal("0.335"),
        2,
    )

    assert first[0].amount == Decimal("0.33")
    assert second[0].amount == Decimal("0.33")
