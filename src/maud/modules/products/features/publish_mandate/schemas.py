"""Corpo de POST /api/v1/products/{id}/mandates/{id}/publish (ADR 0013)."""

from datetime import date

from ninja import Schema
from pydantic import Field


class PublishMandateRequest(Schema):
    effective_from: date
    reason: str = Field(default="", description="Obrigatório da versão 2 em diante.")
