"""Corpo e resposta de POST /api/v1/service-links/{id}/unlink (ADR 0013)."""

from datetime import date
from uuid import UUID

from ninja import Schema
from pydantic import Field


class UnlinkServiceProviderRequest(Schema):
    exit_date: date = Field(description="Entre o dia do vínculo e hoje.")
    reason: str = ""


class ServiceLinkEndedResponse(Schema):
    id: UUID
    exit_date: date
