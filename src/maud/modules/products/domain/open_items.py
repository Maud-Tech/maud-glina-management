"""O que está em aberto num produto, segundo o passivo, e a frase da recusa. Puro.

Inativar, encerrar ou expirar só com tudo zerado (ADR 0015). A recusa cita tudo o que está em
aberto de uma vez, na ordem: operações, posições de clientes, estoque da Glina.
"""

from dataclasses import dataclass
from decimal import Decimal

PENDING_OPERATIONS = "pending_operations"
CUSTOMER_POSITIONS = "customer_positions"
GLINA_INVENTORY = "glina_inventory"


@dataclass(frozen=True, slots=True)
class ProductOpenItems:
    pending_operations: int
    customers: int
    customer_quantity: Decimal
    glina_quantity: Decimal


def open_item_keys(items: ProductOpenItems) -> list[str]:
    keys = []
    if items.pending_operations > 0:
        keys.append(PENDING_OPERATIONS)
    if items.customers > 0:
        keys.append(CUSTOMER_POSITIONS)
    if items.glina_quantity > 0:
        keys.append(GLINA_INVENTORY)
    return keys


def describe_open_items(items: ProductOpenItems) -> list[str]:
    """Uma parte de frase por item em aberto, para a mensagem da recusa."""
    parts = []
    if items.pending_operations > 0:
        n = items.pending_operations
        parts.append(f"{n} {'operação' if n == 1 else 'operações'} aguardando liquidação")
    if items.customers > 0:
        n = items.customers
        word = "cliente" if n == 1 else "clientes"
        parts.append(f"{n} {word} com posição ({_quantity(items.customer_quantity)})")
    if items.glina_quantity > 0:
        parts.append(f"estoque da Glina de {_quantity(items.glina_quantity)}")
    return parts


def _quantity(value: Decimal) -> str:
    return f"{value:,.8f}".replace(",", "_").replace(".", ",").replace("_", ".")
