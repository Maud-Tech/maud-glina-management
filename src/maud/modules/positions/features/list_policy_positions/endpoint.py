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
        "Retorna somente a posição da data informada, preservando uma linha por conta e lote. "
        "Não usa posição de data anterior, não consolida e não calcula valor de mercado."
    ),
)
def get_policy_positions(
    request: HttpRequest, product_code: str, at_date: date
) -> PolicyPositionsResponse:
    return execute(ListPolicyPositionsQuery(product_code=product_code, at_date=at_date))
