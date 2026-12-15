from datetime import date

from django.http import HttpRequest

from maud.modules.positions.features.list_policy_positions.handler import (
    ListPolicyPositionsQuery,
    execute,
)
from maud.modules.positions.features.list_policy_positions.schemas import (
    ErrorResponse,
    PolicyPositionsResponse,
)
from maud.modules.positions.router import router


@router.get(
    "/policies/{product_code}/positions",
    response={200: PolicyPositionsResponse, 404: ErrorResponse},
    summary="Consultar posição da apólice em uma data",
    description=(
        "Rota de compatibilidade. Prefira /products/{product_code}/positions. "
        "Não usa posição de data anterior e não consolida contas ou lotes."
    ),
    deprecated=True,
)
def get_policy_positions_legacy(
    request: HttpRequest, product_code: str, at_date: date
) -> PolicyPositionsResponse:
    return execute(ListPolicyPositionsQuery(product_code=product_code, at_date=at_date))


@router.get(
    "/products/{product_code}/positions",
    response={200: PolicyPositionsResponse, 404: ErrorResponse},
    summary="Consultar posição do produto em uma data",
    description=(
        "Retorna o fechamento, as obrigações e a posição exata da apólice do produto, "
        "preservando uma linha por conta e lote."
    ),
)
def get_product_positions(
    request: HttpRequest, product_code: str, at_date: date
) -> PolicyPositionsResponse:
    return execute(ListPolicyPositionsQuery(product_code=product_code, at_date=at_date))
