"""Abrir ou fechar o único estado corrente de processamento da apólice."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from django.db import transaction

from maud.modules.products.api import open_preliminary_policy_price, policy_view
from maud.modules.transactions.domain.ticket import ProcessingStatus, validate_processing_transition
from maud.modules.transactions.features.schemas import (
    ProcessingStateResponse,
    processing_state_response,
)
from maud.modules.transactions.models import PolicyProcessingState
from maud.shared import outbox
from maud.shared.errors import NotFoundError


@dataclass(frozen=True)
class ChangeProcessingStateCommand:
    actor_id: int
    policy_id: UUID
    processing_date: date
    status: str


@transaction.atomic
def execute(command: ChangeProcessingStateCommand) -> ProcessingStateResponse:
    if policy_view(command.policy_id) is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")
    state = (
        PolicyProcessingState.objects.select_for_update()
        .filter(policy_id=command.policy_id)
        .first()
    )
    validate_processing_transition(
        current_date=state.processing_date if state else None,
        current_status=state.status if state else None,
        target_date=command.processing_date,
        target_status=command.status,
    )
    if state is None:
        state = PolicyProcessingState.objects.create(
            policy_id=command.policy_id,
            processing_date=command.processing_date,
            status=command.status,
            updated_by_id=command.actor_id,
        )
    else:
        state.processing_date = command.processing_date
        state.status = command.status
        state.updated_by_id = command.actor_id
        state.save()
    if command.status == ProcessingStatus.OPEN:
        open_preliminary_policy_price(command.policy_id, command.processing_date)
    outbox.publish(
        "transactions.processing_state_changed",
        aggregate_type="policy",
        aggregate_id=str(command.policy_id),
        payload={
            "policy_id": str(command.policy_id),
            "processing_date": command.processing_date.isoformat(),
            "status": command.status,
        },
    )
    return processing_state_response(state)
