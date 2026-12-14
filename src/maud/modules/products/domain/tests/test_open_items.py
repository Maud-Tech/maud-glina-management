from decimal import Decimal

from maud.modules.products.domain.open_items import (
    ProductOpenItems,
    describe_open_items,
    open_item_keys,
)


def test_nothing_open_has_no_keys_and_no_reasons() -> None:
    items = ProductOpenItems(0, 0, Decimal(0), Decimal(0))

    assert open_item_keys(items) == []
    assert describe_open_items(items) == []


def test_everything_open_is_listed_together_in_fixed_order() -> None:
    items = ProductOpenItems(2, 3, Decimal("150"), Decimal("700.5"))

    assert open_item_keys(items) == [
        "pending_operations",
        "customer_positions",
        "glina_inventory",
    ]
    assert describe_open_items(items) == [
        "2 operações aguardando liquidação",
        "3 clientes com posição (150,00000000)",
        "estoque da Glina de 700,50000000",
    ]


def test_singular_words_for_one_operation_and_one_customer() -> None:
    items = ProductOpenItems(1, 1, Decimal("1234.5"), Decimal(0))

    assert describe_open_items(items) == [
        "1 operação aguardando liquidação",
        "1 cliente com posição (1.234,50000000)",
    ]
