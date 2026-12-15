"""Valida cada apólice independentemente e enfileira o trabalho econômico."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from maud.modules.positions.features.process_daily_range.handler import (
    ProcessDailyRangeCommand,
    enqueue,
)
from maud.modules.transactions.api import initialize_processing_day
from maud.shared.errors import DomainError, NotFoundError


@dataclass(frozen=True)
class EnqueueProcessingBatchCommand:
    actor_id: int
    policy_ids: tuple[UUID, ...]
    mode: str
    target_date: date
    start_date: date | None = None
    reason: str = ""


@dataclass(frozen=True)
class BatchFailure:
    policy_id: UUID
    message: str


@dataclass(frozen=True)
class EnqueueProcessingBatchResult:
    accepted: int
    failures: tuple[BatchFailure, ...]


def execute(command: EnqueueProcessingBatchCommand) -> EnqueueProcessingBatchResult:
    if not command.policy_ids:
        raise DomainError("Selecione ao menos uma apólice.", code="policies_required")
    if len(command.policy_ids) > 100:
        raise DomainError("Selecione no máximo 100 apólices.", code="batch_too_large")
    accepted = 0
    failures: list[BatchFailure] = []
    for policy_id in dict.fromkeys(command.policy_ids):
        try:
            if command.mode == "INITIALIZE":
                initialize_processing_day(
                    policy_id,
                    processing_date=command.target_date,
                    actor_id=command.actor_id,
                )
            else:
                enqueue(
                    ProcessDailyRangeCommand(
                        actor_id=command.actor_id,
                        policy_id=policy_id,
                        start_date=command.start_date if command.mode == "REPROCESS" else None,
                        target_date=command.target_date,
                        reason=command.reason,
                    )
                )
            accepted += 1
        except (DomainError, NotFoundError) as error:
            failures.append(BatchFailure(policy_id, error.message))
    return EnqueueProcessingBatchResult(accepted, tuple(failures))
