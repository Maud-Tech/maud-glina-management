"""Fecha o dia somente quando o cálculo econômico termina com sucesso."""

from dataclasses import dataclass
from uuid import UUID

from maud.modules.positions.features.process_daily_range.handler import (
    ProcessDailyRangeCommand,
)
from maud.modules.positions.features.process_daily_range.handler import (
    execute as process_range,
)
from maud.modules.positions.models import ProcessingRun
from maud.modules.transactions.api import processing_state
from maud.shared.errors import DomainError


@dataclass(frozen=True)
class CloseAndProcessDayCommand:
    actor_id: int
    policy_id: UUID


def execute(command: CloseAndProcessDayCommand) -> ProcessingRun:
    state = processing_state(command.policy_id)
    if state is None or state.status != "OPEN":
        raise DomainError("Abra o dia antes de fechá-lo.", code="processing_not_open")
    return process_range(
        ProcessDailyRangeCommand(
            actor_id=command.actor_id,
            policy_id=command.policy_id,
            target_date=state.processing_date,
        )
    )
