"""GET /api/v1/policies e GET /api/v1/policies/{policy_id}: leitura interna de apólices.

Só leitura (ADR 0008): nenhuma rota daqui altera apólice ou produto. Algumas podem ser repassadas
para fora pela API externa: por isso só saem códigos estáveis e nada de custo (valores, taxas).
A lista é paginada: `limit` (padrão 100, máximo 500) e `offset`; volta `{"items", "count"}`.
"""

from uuid import UUID

from django.http import HttpRequest
from ninja.pagination import LimitOffsetPagination, paginate

from maud.modules.accounts.features.list_policies.handler import (
    ListPoliciesQuery,
    PolicyItem,
    execute,
)
from maud.modules.accounts.router import router
from maud.modules.products.api import POLICY_ACTIVE
from maud.shared.errors import NotFoundError


@router.get("/policies", response=list[PolicyItem], summary="Listar apólices", deprecated=True)
@paginate(LimitOffsetPagination)
def get_policies(request: HttpRequest, status: str = POLICY_ACTIVE) -> list[PolicyItem]:
    """Por padrão, só as ativas. `status=EXPIRED` lista as expiradas."""
    return execute(ListPoliciesQuery(status=status))


@router.get("/policies/{policy_id}", response=PolicyItem, summary="Ver apólice", deprecated=True)
def get_policy(request: HttpRequest, policy_id: UUID) -> PolicyItem:
    found = execute(ListPoliciesQuery(policy_id=policy_id))
    if not found:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")
    return found[0]
