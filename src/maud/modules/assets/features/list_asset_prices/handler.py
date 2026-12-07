"""Listar os preços de ativos gravados para uma data exata."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from django.db.models import Case, F, IntegerField, OuterRef, Subquery, Value, When, Window
from django.db.models.functions import RowNumber

from maud.modules.assets.features.list_asset_prices.schemas import (
    AssetPriceItem,
    AssetPricesResponse,
)
from maud.modules.assets.models import AssetIdentifier, AssetPrice


@dataclass(frozen=True)
class ListAssetPricesQuery:
    at_date: date
    asset_ids: tuple[UUID, ...] = ()
    isins: tuple[str, ...] = ()
    price_type: str | None = None


def execute(query: ListAssetPricesQuery) -> AssetPricesResponse:
    primary_isin = (
        AssetIdentifier.objects.filter(
            asset_id=OuterRef("asset_id"),
            identifier_type=AssetIdentifier.Type.ISIN,
        )
        .order_by("-is_primary", "created_at", "id")
        .values("value")[:1]
    )
    prices = (
        AssetPrice.objects.filter(price_date=query.at_date)
        .select_related("asset", "currency")
        .annotate(response_isin=Subquery(primary_isin))
    )
    if query.asset_ids:
        prices = prices.filter(asset_id__in=query.asset_ids)
    if query.isins:
        prices = prices.filter(
            asset__identifiers__identifier_type=AssetIdentifier.Type.ISIN,
            asset__identifiers__value__in=query.isins,
        ).distinct()
    if query.price_type:
        prices = prices.filter(price_type=query.price_type)
    else:
        prices = prices.annotate(
            price_priority=Case(
                When(price_type=AssetPrice.Type.MKT, then=Value(1)),
                When(price_type=AssetPrice.Type.MD, then=Value(2)),
                When(price_type=AssetPrice.Type.CURVE, then=Value(3)),
                output_field=IntegerField(),
            ),
            asset_price_rank=Window(
                expression=RowNumber(),
                partition_by=[F("asset_id")],
                order_by=[F("price_priority").asc(), F("id").asc()],
            ),
        ).filter(asset_price_rank=1)
    prices = prices.order_by("asset__name", "asset_id")

    return AssetPricesResponse(
        at_date=query.at_date,
        prices=[
            AssetPriceItem(
                asset_id=price.asset_id,
                isin=price.response_isin,
                asset_name=price.asset.name,
                unit_price=price.price,
                currency=price.currency_id,
                price_date=price.price_date,
                price_type=price.price_type,
            )
            for price in prices
        ],
    )
