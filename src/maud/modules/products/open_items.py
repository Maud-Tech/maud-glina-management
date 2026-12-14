"""Recusar inativar, encerrar ou expirar enquanto o passivo tiver algo em aberto (ADR 0015).

Usado por `change_product_status` e `expire_policy`, dentro da transação e com o produto travado.
Pergunta ao passivo na hora, sem cache. Sem resposta do passivo, recusa: nunca suspende sem saber.
"""

from maud.modules.products.domain.open_items import describe_open_items, open_item_keys
from maud.modules.products.ports import OpenItemsReadError, get_open_items_reader
from maud.shared.errors import ConflictError, DomainError


def ensure_no_open_items(product_code: str, action: str) -> None:
    """`action` completa "Não é possível <action> <código>", ex.: "inativar o produto"."""
    try:
        items = get_open_items_reader().get_open_items(product_code)
    except OpenItemsReadError as error:
        raise DomainError(
            f"Não é possível {action} {product_code} agora: o app de passivo não "
            "respondeu se há operações, posições ou estoque em aberto. Tente de novo.",
            code="open_items_unavailable",
        ) from error

    keys = open_item_keys(items)
    if keys:
        raise ConflictError(
            f"Não é possível {action} {product_code}: {'; '.join(describe_open_items(items))}.",
            code="product_has_open_items",
            details={"open_items": keys},
        )
