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


def test_period_return_uses_closing_before_requested_start() -> None:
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
    assert result.effective_end_date == TODAY + timedelta(days=4)
    assert result.period_return == Decimal("0.01")
    assert result.closings[0].daily_return == Decimal("0.02")
    assert result.closings[1].daily_return == Decimal("-0.0098039215686274509803921569")


def test_period_return_is_unavailable_without_previous_closing() -> None:
    setup = create_setup()
    create_closing(setup, TODAY, nav="10000", shares="100", unit_price="100")

    result = execute(ProductMetricsQuery(setup.policy.id, TODAY, TODAY))

    assert result.period_return is None
    assert result.base_date is None
