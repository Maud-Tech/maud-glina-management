from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from maud.modules.accounts.domain.fees import (
    FeeTerms,
    check_effective_date,
    check_reason,
    validate_fee_terms,
)
from maud.shared.errors import DomainError

FEE = FeeTerms(minimum_amount=Decimal("500.00"), variable_rate_pct=Decimal("0.08"))


def test_defaults_follow_what_was_agreed() -> None:
    terms = validate_fee_terms(FEE)

    assert (terms.rate_convention, terms.day_count_basis) == ("LINEAR", 252)
    assert (terms.accrual_frequency, terms.billing_frequency) == ("DAILY", "MONTHLY")
    assert terms.prorate_partial_periods is True


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"minimum_amount": None, "variable_rate_pct": None}, "fee_schedule_empty"),
        ({"minimum_amount": Decimal("-1")}, "fee_amount_invalid"),
        ({"minimum_amount": Decimal("1.005")}, "fee_amount_invalid"),
        ({"variable_rate_pct": Decimal("100")}, "fee_rate_invalid"),
        ({"variable_rate_pct": Decimal("0.1234567")}, "fee_rate_invalid"),
        (
            {"variable_rate_pct": None, "fixed_amount": Decimal("10")},
            "fee_minimum_requires_variable",
        ),
        ({"day_count_basis": 250}, "fee_day_count_invalid"),
        ({"rate_convention": "STEP"}, "fee_option_unknown"),
        ({"accrual_frequency": "MONTHLY"}, "fee_accrual_day_invalid"),
        ({"accrual_frequency": "MONTHLY", "accrual_day_of_month": 32}, "fee_accrual_day_invalid"),
    ],
)
def test_invalid_fee_terms_are_rejected(changes: dict[str, object], code: str) -> None:
    with pytest.raises(DomainError) as error:
        validate_fee_terms(replace(FEE, **changes))  # type: ignore[arg-type]
    assert error.value.code == code


def test_monthly_accrual_keeps_the_day_and_daily_drops_it() -> None:
    monthly = validate_fee_terms(replace(FEE, accrual_frequency="MONTHLY", accrual_day_of_month=31))
    daily = validate_fee_terms(replace(FEE, accrual_day_of_month=10))

    assert (monthly.accrual_day_of_month, daily.accrual_day_of_month) == (31, None)


def test_fixed_only_fee_is_accepted() -> None:
    validate_fee_terms(FeeTerms(fixed_amount=Decimal("1000.00"), fixed_period="ANNUAL"))


def test_new_version_starts_after_previous_and_needs_reason() -> None:
    check_effective_date(date(2027, 1, 1), None)
    with pytest.raises(DomainError) as error:
        check_effective_date(date(2027, 1, 1), date(2027, 1, 1))
    assert error.value.code == "fee_effective_date_not_after_previous"

    assert check_reason(1, " ") == ""
    with pytest.raises(DomainError) as error:
        check_reason(2, " ")
    assert error.value.code == "fee_reason_required"
