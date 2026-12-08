"""Corpo de PATCH /api/v1/products/{id}: só os campos que mudam (ADR 0013).

Campo ausente (ou `null`, fora das datas) fica como está; `null` numa data limpa a data.
"""

from datetime import date

from ninja import Schema


class UpdateProductRequest(Schema):
    code: str | None = None
    name: str | None = None
    description: str | None = None
    base_currency: str | None = None
    launch_date: date | None = None
    closing_date: date | None = None
    reason: str = ""
