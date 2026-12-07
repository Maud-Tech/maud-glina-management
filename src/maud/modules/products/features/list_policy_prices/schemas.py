"""Schemas da consulta de preços da apólice por período."""

from datetime import date
from decimal import Decimal

from ninja import Schema

from maud.modules.products.domain.policy import PolicyPriceStatus


class PolicyPriceItem(Schema):
    reference_date: date
    unit_price: Decimal
    version: int
    status: PolicyPriceStatus


class PolicyPricesResponse(Schema):
    product_code: str
    currency: str
    start_date: date
    end_date: date
    prices: list[PolicyPriceItem]


class PolicyPriceRangeErrorResponse(Schema):
    code: str
    message: str
