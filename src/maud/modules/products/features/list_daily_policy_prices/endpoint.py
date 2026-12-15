"""GET /api/v1/policies/{product_code}/daily-prices."""

from datetime import date

from django.http import HttpRequest
from ninja import Router, Status

from maud.modules.products.features.list_daily_policy_prices.handler import (
    DailyPriceRangeError,
    ListDailyPolicyPricesQuery,
    execute,
)
from maud.modules.products.features.list_daily_policy_prices.schemas import (
    DailyPolicyPricesErrorResponse,
    DailyPolicyPricesResponse,
)

router = Router(tags=["policies"])

DESCRIPTION = """Preço da apólice em **cada dia** do período (as duas pontas incluídas, até 366
dias), numa chamada só. Mesma regra de `/price` para um dia: vale o último preço gravado até o dia
(na mesma data, a maior versão); sem nenhum, o preço temporário com `is_default=true`.

`on` é o dia pedido; `reference_date`, a data do preço usado. Erros: `400 invalid_date_range`,
`400 date_range_too_large`, `404 policy_not_found`, `404 price_not_available` (sem preço e com o
temporário desligado), `422 price_currency_mismatch`."""


@router.get(
    "/policies/{product_code}/daily-prices",
    response={
        200: DailyPolicyPricesResponse,
        400: DailyPolicyPricesErrorResponse,
        404: DailyPolicyPricesErrorResponse,
        422: DailyPolicyPricesErrorResponse,
    },
    summary="Preço da apólice em cada dia do período (compatibilidade)",
    description=DESCRIPTION,
    deprecated=True,
)
def get_daily_policy_prices_legacy(
    request: HttpRequest,
    product_code: str,
    start_date: date,
    end_date: date,
    currency: str,
) -> Status[DailyPolicyPricesResponse] | Status[DailyPolicyPricesErrorResponse]:
    try:
        result = execute(ListDailyPolicyPricesQuery(product_code, currency, start_date, end_date))
    except DailyPriceRangeError as error:
        return Status(400, DailyPolicyPricesErrorResponse(code=error.code, message=error.message))
    return Status(200, result)


@router.get(
    "/products/{product_code}/daily-prices",
    response={
        200: DailyPolicyPricesResponse,
        400: DailyPolicyPricesErrorResponse,
        404: DailyPolicyPricesErrorResponse,
        422: DailyPolicyPricesErrorResponse,
    },
    summary="Preço do produto em cada dia do período",
    description=DESCRIPTION,
)
def get_daily_product_prices(
    request: HttpRequest,
    product_code: str,
    start_date: date,
    end_date: date,
    currency: str,
) -> Status[DailyPolicyPricesResponse] | Status[DailyPolicyPricesErrorResponse]:
    try:
        result = execute(ListDailyPolicyPricesQuery(product_code, currency, start_date, end_date))
    except DailyPriceRangeError as error:
        return Status(400, DailyPolicyPricesErrorResponse(code=error.code, message=error.message))
    return Status(200, result)
