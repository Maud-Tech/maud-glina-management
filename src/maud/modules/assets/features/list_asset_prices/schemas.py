"""Schemas do GET /api/v1/assets/prices."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from ninja import Schema


class AssetPriceItem(Schema):
    asset_id: UUID
    isin: str | None
    asset_name: str
    unit_price: Decimal
    currency: str
    price_date: date
    price_type: str


class AssetPricesResponse(Schema):
    at_date: date
    prices: list[AssetPriceItem]
