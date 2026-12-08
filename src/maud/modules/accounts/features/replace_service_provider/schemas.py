"""Corpo de POST /api/v1/service-links/{id}/replace (ADR 0014)."""

from datetime import date
from uuid import UUID

from ninja import Schema
from pydantic import Field


class ReplaceServiceProviderRequest(Schema):
    provider_id: UUID = Field(description="Novo prestador, com o mesmo papel do vínculo atual.")
    exit_date: date = Field(description="Saída do atual: entre o dia do vínculo e hoje.")
    reason: str = ""
