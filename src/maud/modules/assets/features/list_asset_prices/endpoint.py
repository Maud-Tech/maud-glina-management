"""GET /api/v1/assets/prices."""

from datetime import date
from typing import Annotated
from uuid import UUID

from django.http import HttpRequest
from ninja import Query

from maud.modules.assets.features.list_asset_prices.handler import (
    ListAssetPricesQuery,
    execute,
)
from maud.modules.assets.features.list_asset_prices.schemas import AssetPricesResponse
from maud.modules.assets.router import router


@router.get("/prices", response=AssetPricesResponse, summary="Listar preços de ativos")
def get_asset_prices(
    request: HttpRequest,
    at_date: date,
    asset_ids: Annotated[list[UUID] | None, Query(alias="asset_ids[]")] = None,
    isins: Annotated[list[str] | None, Query(alias="isins[]")] = None,
    price_type: Annotated[str | None, Query(pattern="^(MKT|MD|CURVE)$")] = None,
) -> AssetPricesResponse:
    return execute(
        ListAssetPricesQuery(
            at_date=at_date,
            asset_ids=tuple(asset_ids or ()),
            isins=tuple(isin.strip() for isin in isins or () if isin.strip()),
            price_type=price_type,
        )
    )
