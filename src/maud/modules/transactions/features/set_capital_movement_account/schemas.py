from uuid import UUID

from ninja import Schema
from pydantic import Field


class CapitalMovementAccountRequest(Schema):
    account_id: UUID


class CapitalMovementAccountResponse(Schema):
    policy_id: UUID
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    account_id: UUID
