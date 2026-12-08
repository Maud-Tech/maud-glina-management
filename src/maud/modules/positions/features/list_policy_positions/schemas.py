from datetime import date
from decimal import Decimal
from uuid import UUID

from ninja import Schema


class AssetIdentifierItem(Schema):
    type: str
    value: str
    is_primary: bool


class PositionAssetItem(Schema):
    asset_id: UUID
    name: str
    short_name: str
    family: str
    currency: str
    identifiers: list[AssetIdentifierItem]


class PolicyPositionItem(Schema):
    position_id: UUID
    account_id: UUID
    asset: PositionAssetItem
    open_date: date
    adjusted_open_price: Decimal | None
    quantity: Decimal
    open_price: Decimal | None
    current_price: Decimal | None
    price_type: str
    price_reference_date: date | None
    income_tax: Decimal | None
    position_factor: Decimal
    observation: str


class PolicyPositionsResponse(Schema):
    product_code: str
    position_date: date
    positions: list[PolicyPositionItem]


class ErrorResponse(Schema):
    code: str
    message: str
