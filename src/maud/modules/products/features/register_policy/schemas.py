"""Corpo de POST /api/v1/products/{id}/policy (ADR 0013). A moeda é a moeda-base do produto."""

from datetime import date
from uuid import UUID

from ninja import Schema
from pydantic import Field


class RegisterPolicyRequest(Schema):
    policy_number: str
    insurer_entity_id: UUID = Field(description="Empresa seguradora (pessoa jurídica).")
    effective_from: date
    effective_until: date | None = None
    issue_date: date | None = None
