"""Schemas do preço da apólice em cada dia de um período."""

from datetime import date
from decimal import Decimal

from ninja import Schema

from maud.modules.products.domain.policy import PolicyPriceStatus


class DailyPolicyPriceItem(Schema):
    on: date
    unit_price: Decimal
    reference_date: date
    version: int | None
    status: PolicyPriceStatus
    is_default: bool


class DailyPolicyPricesResponse(Schema):
    product_code: str
    currency: str
    start_date: date
    end_date: date
    prices: list[DailyPolicyPriceItem]


class DailyPolicyPricesErrorResponse(Schema):
    code: str
    message: str
