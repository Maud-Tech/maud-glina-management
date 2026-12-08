"""Corpo de PATCH /api/v1/accounts/{id}: só os campos que mudam (ADR 0013)."""

from datetime import date
from uuid import UUID

from ninja import Schema


class UpdateAccountRequest(Schema):
    external_id: str | None = None
    effective_from: date | None = None
    effective_until: date | None = None
    account_type: str | None = None
    executed_by: str | None = None
    order_channel: str | None = None
    cash_account_id: str | None = None
    statement_source: str | None = None
    statement_frequency: str | None = None
    asset_identifier: str | None = None
    notes: str | None = None
    custodian_id: UUID | None = None
    broker_id: UUID | None = None
    currency: str | None = None
    reason: str = ""
