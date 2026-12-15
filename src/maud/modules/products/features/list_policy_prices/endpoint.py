"""GET /api/v1/policies/{product_code}/prices."""

from datetime import date

from django.http import HttpRequest
from ninja import Router, Status

from maud.modules.products.features.list_policy_prices.handler import (
    ListPolicyPricesQuery,
    PolicyPriceRangeError,
    execute,
)
from maud.modules.products.features.list_policy_prices.schemas import (
    PolicyPriceRangeErrorResponse,
    PolicyPricesResponse,
)

router = Router(tags=["policies"])


@router.get(
    "/policies/{product_code}/prices",
    response={
        200: PolicyPricesResponse,
        400: PolicyPriceRangeErrorResponse,
        404: PolicyPriceRangeErrorResponse,
    },
    summary="Listar preços da apólice por período (compatibilidade)",
    deprecated=True,
)
def get_policy_prices_legacy(
    request: HttpRequest,
    product_code: str,
    start_date: date,
    end_date: date,
) -> Status[PolicyPricesResponse] | Status[PolicyPriceRangeErrorResponse]:
    try:
        result = execute(ListPolicyPricesQuery(product_code, start_date, end_date))
    except PolicyPriceRangeError as error:
        return Status(400, PolicyPriceRangeErrorResponse(code=error.code, message=error.message))
    return Status(200, result)


@router.get(
    "/products/{product_code}/prices",
    response={
        200: PolicyPricesResponse,
        400: PolicyPriceRangeErrorResponse,
        404: PolicyPriceRangeErrorResponse,
    },
    summary="Listar preços do produto por período",
)
def get_product_prices(
    request: HttpRequest,
    product_code: str,
    start_date: date,
    end_date: date,
) -> Status[PolicyPricesResponse] | Status[PolicyPriceRangeErrorResponse]:
    try:
        result = execute(ListPolicyPricesQuery(product_code, start_date, end_date))
    except PolicyPriceRangeError as error:
        return Status(400, PolicyPriceRangeErrorResponse(code=error.code, message=error.message))
    return Status(200, result)
