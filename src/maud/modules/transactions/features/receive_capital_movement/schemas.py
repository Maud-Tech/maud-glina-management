from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from ninja import Schema
from pydantic import Field


class CapitalMovementRequest(Schema):
    operation_id: UUID
    product_code: str = Field(pattern=r"^\d{12}$")
    operation_type: Literal["CONTRIBUTION", "REDEMPTION"]
    paid_amount: Decimal = Field(gt=0, max_digits=20, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    paid_at: datetime
    payment_reference: str = Field(default="", max_length=200)


class CapitalMovementResponse(Schema):
    operation_id: UUID
    status: Literal["PENDING", "BOOKED"]
    ticket_id: UUID | None = None
    pending_reason: str = ""
