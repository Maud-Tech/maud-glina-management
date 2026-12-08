from dataclasses import dataclass
from datetime import date

from maud.modules.accounts.api import policy_account_ids
from maud.modules.assets.api import asset_views
from maud.modules.positions.features.list_policy_positions.schemas import (
    AssetIdentifierItem,
    PolicyPositionItem,
    PolicyPositionsResponse,
    PositionAssetItem,
)
from maud.modules.positions.models import ClosedPosition
from maud.modules.products.api import policy_view_by_product_code
from maud.shared.errors import NotFoundError


@dataclass(frozen=True)
class ListPolicyPositionsQuery:
    product_code: str
    at_date: date


def execute(query: ListPolicyPositionsQuery) -> PolicyPositionsResponse:
    policy = policy_view_by_product_code(query.product_code)
    if policy is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")

    positions = list(
        ClosedPosition.objects.filter(
            account_id__in=policy_account_ids(policy.id), position_date=query.at_date
        ).order_by("account_id", "asset_id", "open_date", "open_price", "id")
    )
    assets = asset_views({position.asset_id for position in positions})
    items: list[PolicyPositionItem] = []
    for position in positions:
        asset = assets[position.asset_id]
        items.append(
            PolicyPositionItem(
                position_id=position.id,
                account_id=position.account_id,
                asset=PositionAssetItem(
                    asset_id=asset.id,
                    name=asset.name,
                    short_name=asset.short_name,
                    family=asset.family,
                    currency=asset.currency,
                    identifiers=[
                        AssetIdentifierItem(
                            type=identifier.type,
                            value=identifier.value,
                            is_primary=identifier.is_primary,
                        )
                        for identifier in asset.identifiers
                    ],
                ),
                open_date=position.open_date,
                adjusted_open_price=position.adjusted_open_price,
                quantity=position.quantity,
                open_price=position.open_price,
                current_price=position.current_price,
                price_type=position.price_type,
                price_reference_date=position.price_reference_date,
                income_tax=position.income_tax,
                position_factor=position.position_factor,
                observation=position.observation,
            )
        )
    return PolicyPositionsResponse(
        product_code=policy.product_code,
        position_date=query.at_date,
        positions=items,
    )
