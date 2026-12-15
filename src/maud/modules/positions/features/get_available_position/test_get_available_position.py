from datetime import timedelta
from decimal import Decimal

import pytest

from maud.modules.positions.features.get_available_position.handler import (
    AvailablePositionQuery,
    execute,
)
from maud.modules.positions.models import ClosedPosition
from maud.modules.positions.tests.factories import create_closing
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def test_sell_form_shows_available_position_for_selected_asset() -> None:
    setup = create_setup()
    closing = create_closing(setup, TODAY, nav="1000", shares="10", unit_price="100")
    for offset, quantity in enumerate(("60", "40")):
        ClosedPosition.objects.create(
            closing=closing,
            account=setup.account,
            asset=setup.asset,
            position_date=TODAY,
            open_date=TODAY - timedelta(days=offset),
            quantity=Decimal(quantity),
            current_price=Decimal("10"),
        )

    result = execute(AvailablePositionQuery(setup.policy.id, setup.account.id, setup.asset.id))

    assert result.quantity == Decimal("100")
    assert result.position_date == TODAY
