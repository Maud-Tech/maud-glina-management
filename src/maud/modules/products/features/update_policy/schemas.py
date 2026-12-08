"""Corpo de PATCH /api/v1/products/{id}/policy: só os campos que mudam (ADR 0013)."""

from datetime import date
from uuid import UUID

from ninja import Schema


class UpdatePolicyRequest(Schema):
    policy_number: str | None = None
    insurer_entity_id: UUID | None = None
    effective_from: date | None = None
    effective_until: date | None = None
    issue_date: date | None = None
    reason: str = ""
