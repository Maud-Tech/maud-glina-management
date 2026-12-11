from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from ninja import Schema

from maud.modules.transactions.models import PolicyProcessingState, TransactionTicket


class TransactionLegRequest(Schema):
    account_id: UUID
    asset_id: UUID
    quantity: Decimal
    unit_price: Decimal | None = None
    financial_amount: Decimal | None = None


class TicketRequest(Schema):
    policy_id: UUID
    transaction_type: str
    operation_date: date
    settlement_date: date
    policy_share_quantity: Decimal | None = None
    legs: list[TransactionLegRequest]
    observation: str = ""
    source_provider: str = ""
    source_locator: str = ""


class TransactionLegResponse(Schema):
    id: UUID
    account_id: UUID
    asset_id: UUID
    quantity: Decimal
    unit_price: Decimal | None
    financial_amount: Decimal | None


class TicketResponse(Schema):
    id: UUID
    policy_id: UUID
    transaction_type: str
    operation_date: date
    settlement_date: date
    policy_share_quantity: Decimal | None
    observation: str
    source_provider: str
    source_locator: str
    created_at: datetime
    updated_at: datetime
    legs: list[TransactionLegResponse]


class ProcessingStateRequest(Schema):
    processing_date: date
    status: str


class ProcessingStateResponse(Schema):
    policy_id: UUID
    processing_date: date
    status: str
    updated_at: datetime


def ticket_response(ticket: TransactionTicket) -> TicketResponse:
    return TicketResponse(
        id=ticket.id,
        policy_id=ticket.policy_id,
        transaction_type=ticket.transaction_type,
        operation_date=ticket.operation_date,
        settlement_date=ticket.settlement_date,
        policy_share_quantity=ticket.policy_share_quantity,
        observation=ticket.observation,
        source_provider=ticket.source_provider,
        source_locator=ticket.source_locator,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        legs=[TransactionLegResponse.model_validate(leg) for leg in ticket.legs.all()],
    )


def processing_state_response(state: PolicyProcessingState) -> ProcessingStateResponse:
    return ProcessingStateResponse.model_validate(state)
