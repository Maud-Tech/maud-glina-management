from datetime import date
from decimal import Decimal
from typing import Any

from maud.modules.positions.models import DailyClosing, ProcessingRun


def create_closing(
    setup: Any,
    on: date,
    *,
    nav: str,
    shares: str,
    unit_price: str,
) -> DailyClosing:
    run = ProcessingRun.objects.create(
        policy=setup.policy,
        mode="NORMAL",
        start_date=on,
        target_date=on,
        status="COMPLETED",
        last_completed_date=on,
        created_by=setup.actor,
    )
    return DailyClosing.objects.create(
        policy=setup.policy,
        run=run,
        closing_date=on,
        net_asset_value=Decimal(nav),
        share_quantity=Decimal(shares),
        unit_price=Decimal(unit_price),
    )
