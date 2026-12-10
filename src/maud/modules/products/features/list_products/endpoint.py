"""GET /api/v1/products e GET /api/v1/products/{product_id}: leitura interna de produtos.

Só leitura (ADR 0008). Quem registra operação confere `accepts_operations` antes; o valor é do
dia `as_of` e muda sozinho com o tempo (fim da vigência), então a cópia de quem lê tem de ser
relida todo dia, além de quando `updated_at` mudar.
A lista é paginada: `limit` (padrão 100, máximo 500) e `offset`; volta `{"items", "count"}`.
"""

from datetime import datetime
from uuid import UUID

from django.http import HttpRequest
from ninja.pagination import LimitOffsetPagination, paginate

from maud.modules.products.features.list_products.handler import (
    ListProductsQuery,
    ProductListItem,
    execute,
)
from maud.modules.products.router import router
from maud.shared.errors import NotFoundError


@router.get("", response=list[ProductListItem], summary="Listar produtos")
@paginate(LimitOffsetPagination)
def get_products(
    request: HttpRequest,
    code: str | None = None,
    search: str | None = None,
    status: str | None = None,
    accepts_operations: bool | None = None,
    updated_since: datetime | None = None,
) -> list[ProductListItem]:
    return execute(
        ListProductsQuery(
            code=code,
            search=search,
            status=status,
            accepts_operations=accepts_operations,
            updated_since=updated_since,
        )
    )


@router.get("/{product_id}", response=ProductListItem, summary="Ver produto")
def get_product(request: HttpRequest, product_id: UUID) -> ProductListItem:
    found = execute(ListProductsQuery(product_id=product_id))
    if not found:
        raise NotFoundError("Produto não encontrado.", code="product_not_found")
    return found[0]
