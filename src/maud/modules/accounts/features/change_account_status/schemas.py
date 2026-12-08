"""Corpo de POST /api/v1/accounts/{id}/status (ADR 0013)."""

from ninja import Schema
from pydantic import Field


class ChangeAccountStatusRequest(Schema):
    status: str = Field(description="ACTIVE, INACTIVE ou CLOSED.")
    reason: str = ""
