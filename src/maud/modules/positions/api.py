"""Fachada pública do módulo positions."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from maud.modules.positions.features.close_and_process_day.handler import (
    CloseAndProcessDayCommand,
)
from maud.modules.positions.features.close_and_process_day.handler import (
    execute as _close_and_process_day,
)
from maud.modules.positions.models import DailyClosing


@dataclass(frozen=True)
class ProcessingResult:
    status: str
    error_code: str
    error_message: str


@dataclass(frozen=True)
class ClosingView:
    closing_date: date
    status: str
    net_asset_value: Decimal
    share_quantity: Decimal
    unit_price: Decimal
    warnings: tuple[str, ...]


def close_and_process_day(actor_id: int, policy_id: UUID) -> ProcessingResult:
    """Fecha e processa o dia aberto, como o menu de Processamento (mesma slice)."""
    run = _close_and_process_day(CloseAndProcessDayCommand(actor_id=actor_id, policy_id=policy_id))
    return ProcessingResult(run.status, run.error_code, run.error_message)


def daily_closing(policy_id: UUID, closing_date: date) -> ClosingView | None:
    """O fechamento corrente da apólice nesse dia, se existe."""
    closing = DailyClosing.objects.filter(policy_id=policy_id, closing_date=closing_date).first()
    if closing is None:
        return None
    return ClosingView(
        closing_date=closing.closing_date,
        status=closing.status,
        net_asset_value=closing.net_asset_value,
        share_quantity=closing.share_quantity,
        unit_price=closing.unit_price,
        warnings=tuple(str(item) for item in closing.warnings),
    )
