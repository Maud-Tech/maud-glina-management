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
    account_external_id: str
    custodian_name: str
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
    market_value: Decimal | None
    observation: str


class PolicyObligationItem(Schema):
    ticket_id: UUID | None = None
    event_id: UUID | None = None
    source_type: str = "TICKET"
    account_id: UUID
    account_external_id: str
    custodian_name: str
    currency: str
    amount: Decimal
    nature: str
    asset_id: UUID | None = None
    recognition_date: date | None = None
    eligible_quantity: Decimal | None = None


class PolicyClosingItem(Schema):
    status: str
    net_asset_value: Decimal
    share_quantity: Decimal
    unit_price: Decimal
    warnings: list[str]


class PolicyPositionTotals(Schema):
    invested_value: Decimal
    cash_value: Decimal
    receivable_value: Decimal
    payable_value: Decimal


class PolicyPositionsResponse(Schema):
    policy_id: UUID
    policy_number: str
    product_code: str
    currency: str
    position_date: date
    closing: PolicyClosingItem | None
    totals: PolicyPositionTotals
    positions: list[PolicyPositionItem]
    obligations: list[PolicyObligationItem]


class ErrorResponse(Schema):
    code: str
    message: str
