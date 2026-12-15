from datetime import timedelta
from decimal import Decimal

import pytest

from maud.modules.positions.features.view_product_metrics.handler import (
    ProductMetricsQuery,
    execute,
)
from maud.modules.positions.tests.factories import create_closing
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def test_period_after_inception_still_uses_previous_closing() -> None:
    setup = create_setup()
    create_closing(setup, TODAY, nav="10000", shares="100", unit_price="100")
    create_closing(setup, TODAY + timedelta(days=3), nav="10200", shares="100", unit_price="102")
    create_closing(setup, TODAY + timedelta(days=4), nav="10100", shares="100", unit_price="101")

    result = execute(
        ProductMetricsQuery(
            setup.policy.id,
            TODAY + timedelta(days=3),
            TODAY + timedelta(days=4),
        )
    )

    assert result.base_date == TODAY
    assert result.base_unit_price == Decimal("100")
    assert result.effective_end_date == TODAY + timedelta(days=4)
    assert result.period_return == Decimal("0.01")
    assert result.closings[0].daily_return == Decimal("0.02")
    assert result.closings[1].daily_return == Decimal("-0.0098039215686274509803921569")


def test_first_closing_return_uses_initial_unit_price() -> None:
    setup = create_setup()
    create_closing(setup, TODAY, nav="83340", shares="1000", unit_price="83.34")

    result = execute(ProductMetricsQuery(setup.policy.id, TODAY, TODAY))

    assert result.base_date is None
    assert result.base_unit_price == Decimal("100")
    assert result.closings[0].daily_return == Decimal("-0.1666")
    assert result.period_return == Decimal("-0.1666")


def test_period_return_from_inception_uses_initial_unit_price() -> None:
    setup = create_setup()
    create_closing(setup, TODAY, nav="83340", shares="1000", unit_price="83.34")
    create_closing(
        setup,
        TODAY + timedelta(days=1),
        nav="100000",
        shares="1000",
        unit_price="100",
    )

    result = execute(ProductMetricsQuery(setup.policy.id, TODAY, TODAY + timedelta(days=1)))

    assert result.period_return == Decimal("0")
    assert result.closings[1].daily_return == Decimal("100") / Decimal("83.34") - Decimal("1")


def test_first_closing_at_initial_unit_price_returns_zero() -> None:
    setup = create_setup()
    create_closing(setup, TODAY, nav="10000", shares="100", unit_price="100")

    result = execute(ProductMetricsQuery(setup.policy.id, TODAY, TODAY))

    assert result.closings[0].daily_return == Decimal("0")
    assert result.period_return == Decimal("0")
