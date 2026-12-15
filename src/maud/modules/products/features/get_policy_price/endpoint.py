"""GET /api/v1/policies/{product_code}/price."""

from datetime import date

from django.http import HttpRequest
from ninja import Router

from maud.modules.products.features.get_policy_price.handler import (
    GetPolicyPriceQuery,
    PolicyPriceResponse,
    execute,
)

router = Router(tags=["policies"])


@router.get(
    "/policies/{product_code}/price",
    response=PolicyPriceResponse,
    summary="Ver preço (compatibilidade)",
    deprecated=True,
)
def get_policy_price_legacy(
    request: HttpRequest, product_code: str, on: date, currency: str
) -> PolicyPriceResponse:
    return execute(GetPolicyPriceQuery(product_code=product_code, currency=currency, on=on))


@router.get("/products/{product_code}/price", response=PolicyPriceResponse, summary="Ver preço")
def get_product_price(
    request: HttpRequest, product_code: str, on: date, currency: str
) -> PolicyPriceResponse:
    return execute(GetPolicyPriceQuery(product_code=product_code, currency=currency, on=on))
