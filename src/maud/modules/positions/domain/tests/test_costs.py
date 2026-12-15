"""Regras matemáticas da apropriação de custos."""

from decimal import Decimal

from maud.modules.positions.domain.costs import calculate_daily_cost


def test_daily_linear_cost_uses_previous_closing_net_assets() -> None:
    result = calculate_daily_cost(
        base=Decimal("10000000"),
        annual_rate_pct=Decimal("1"),
        convention="LINEAR",
        day_count_basis=252,
        business_days_in_month=20,
        minimum_monthly=None,
        fixed_amount=None,
        fixed_period="MONTHLY",
    )
    assert result.accrued_amount == Decimal("396.825396825397")


def test_daily_exponential_cost_uses_previous_closing_net_assets() -> None:
    result = calculate_daily_cost(
        base=Decimal("10000000"),
        annual_rate_pct=Decimal("1"),
        convention="EXPONENTIAL",
        day_count_basis=252,
        business_days_in_month=20,
        minimum_monthly=None,
        fixed_amount=None,
        fixed_period="MONTHLY",
    )
    assert result.accrued_amount == Decimal("394.862194537663")


def test_fixed_and_minimum_costs_are_prorated_over_business_days() -> None:
    result = calculate_daily_cost(
        base=Decimal("100"),
        annual_rate_pct=Decimal("1"),
        convention="LINEAR",
        day_count_basis=252,
        business_days_in_month=20,
        minimum_monthly=Decimal("1000"),
        fixed_amount=Decimal("1200"),
        fixed_period="ANNUAL",
    )
    assert result.minimum_amount == Decimal("50.000000000000")
    assert result.fixed_amount == Decimal("5.000000000000")
    assert result.accrued_amount == Decimal("55.000000000000")
