"""Fachada pública do módulo transactions."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from django.db import models

from maud.modules.transactions.models import PolicyProcessingState, TransactionTicket


@dataclass(frozen=True)
class ProcessingStateView:
    processing_date: date
    status: str


@dataclass(frozen=True)
class ProcessingQueueSnapshot:
    policy_id: UUID
    processing_date: date | None
    status: str
    ticket_count: int
    operation_count: int
    quotation_count: int
    settlement_count: int
    asset_ids: frozenset[UUID]
    exact_price_asset_ids: frozenset[UUID]


def processing_state(policy_id: UUID) -> ProcessingStateView | None:
    state = PolicyProcessingState.objects.filter(policy_id=policy_id).first()
    if state is None:
        return None
    return ProcessingStateView(processing_date=state.processing_date, status=state.status)


def processing_policy_ids(status: str | None = None) -> frozenset[UUID]:
    """Apólices que já possuem estado, opcionalmente filtradas por OPEN/CLOSED."""
    states = PolicyProcessingState.objects.all()
    if status:
        states = states.filter(status=status)
    return frozenset(states.values_list("policy_id", flat=True))


def processing_queue_snapshots(
    policy_ids: tuple[UUID, ...],
) -> dict[UUID, ProcessingQueueSnapshot]:
    """Resumo do dia corrente de várias apólices, sem consulta por linha."""
    states = {
        state.policy_id: state
        for state in PolicyProcessingState.objects.filter(policy_id__in=policy_ids)
    }
    tickets_filter = models.Q(pk__in=[])
    for policy_id, state in states.items():
        tickets_filter |= models.Q(policy_id=policy_id) & (
            models.Q(operation_date=state.processing_date)
            | models.Q(quotation_date=state.processing_date)
            | models.Q(settlement_date=state.processing_date)
        )
    tickets = TransactionTicket.objects.filter(tickets_filter).prefetch_related("legs")
    grouped: dict[UUID, list[TransactionTicket]] = {policy_id: [] for policy_id in policy_ids}
    for ticket in tickets:
        grouped[ticket.policy_id].append(ticket)

    snapshots: dict[UUID, ProcessingQueueSnapshot] = {}
    for policy_id in policy_ids:
        policy_state = states.get(policy_id)
        if policy_state is None:
            snapshots[policy_id] = ProcessingQueueSnapshot(
                policy_id, None, "NOT_STARTED", 0, 0, 0, 0, frozenset(), frozenset()
            )
            continue
        policy_tickets = grouped[policy_id]
        assets: set[UUID] = set()
        exact_assets: set[UUID] = set()
        for ticket in policy_tickets:
            ticket_assets = {leg.asset_id for leg in ticket.legs.all()}
            assets.update(ticket_assets)
            if ticket.quotation_date == policy_state.processing_date:
                exact_assets.update(ticket_assets)
        snapshots[policy_id] = ProcessingQueueSnapshot(
            policy_id=policy_id,
            processing_date=policy_state.processing_date,
            status=policy_state.status,
            ticket_count=len(policy_tickets),
            operation_count=sum(
                ticket.operation_date == policy_state.processing_date for ticket in policy_tickets
            ),
            quotation_count=sum(
                ticket.quotation_date == policy_state.processing_date for ticket in policy_tickets
            ),
            settlement_count=sum(
                ticket.settlement_date == policy_state.processing_date for ticket in policy_tickets
            ),
            asset_ids=frozenset(assets),
            exact_price_asset_ids=frozenset(exact_assets),
        )
    return snapshots


def ticket_effects_on(policy_id: UUID, on: date) -> tuple[dict[str, object], ...]:
    """Boletas que produzem efeito de operação, cotização ou liquidação em um dia."""
    tickets = (
        TransactionTicket.objects.filter(policy_id=policy_id)
        .filter(
            models.Q(operation_date=on) | models.Q(quotation_date=on) | models.Q(settlement_date=on)
        )
        .prefetch_related("legs")
        .order_by("created_at", "id")
    )
    return tuple(
        {
            "ticket_id": ticket.id,
            "transaction_type": ticket.transaction_type,
            "operation_date": ticket.operation_date,
            "quotation_date": ticket.quotation_date,
            "settlement_date": ticket.settlement_date,
            "effects": tuple(
                effect
                for effect, effect_date in (
                    ("OPERATION", ticket.operation_date),
                    ("QUOTATION", ticket.quotation_date),
                    ("SETTLEMENT", ticket.settlement_date),
                )
                if effect_date == on
            ),
            "legs": tuple(
                {
                    "leg_id": leg.id,
                    "account_id": leg.account_id,
                    "asset_id": leg.asset_id,
                    "quantity": leg.quantity,
                    "quantity_origin": leg.quantity_origin,
                    "unit_price": leg.unit_price,
                    "financial_amount": leg.financial_amount,
                }
                for leg in ticket.legs.all()
            ),
        }
        for ticket in tickets
    )


__all__ = [
    "ProcessingQueueSnapshot",
    "ProcessingStateView",
    "processing_policy_ids",
    "processing_queue_snapshots",
    "processing_state",
    "ticket_effects_on",
]
