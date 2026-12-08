"""Corpo de POST /api/v1/products (ADR 0013). A resposta é o `ProductResponse` da slice."""

from datetime import date

from ninja import Schema
from pydantic import Field


class CreateProductRequest(Schema):
    code: str = Field(description="Código único do produto (maiúsculas, números, - e _).")
    name: str
    description: str = ""
    base_currency: str = Field(default="USD", description="Moeda-base (ISO 4217).")
    launch_date: date | None = Field(
        default=None, description="Lançamento. Sem ele, a data do envio."
    )
    closing_date: date | None = None
