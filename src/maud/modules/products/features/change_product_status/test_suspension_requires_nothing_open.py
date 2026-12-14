"""Inativar ou encerrar só com nada em aberto no passivo (ADR 0015)."""

from decimal import Decimal
from typing import Any

import pytest

from maud.modules.products.api import ProductOpenItems
from maud.modules.products.features.change_product_status.handler import (
    ChangeProductStatusCommand,
    execute,
)
from maud.modules.products.models import Product, ProductChange
from maud.modules.products.responses import MandateResponse, PolicyResponse, ProductResponse
from maud.modules.products.testing import FakeOpenItemsReader
from maud.shared.errors import ConflictError, DomainError

pytestmark = pytest.mark.django_db
CODE = "GLINA-USD-01"


@pytest.fixture
def active(
    actor: Any, product: ProductResponse, policy: PolicyResponse, published_mandate: MandateResponse
) -> ProductResponse:
    return change(actor, product, "ACTIVE")


def change(actor: Any, product: ProductResponse, status: str) -> ProductResponse:
    return execute(
        ChangeProductStatusCommand(actor_id=actor.id, product_id=product.id, status=status)
    )


def test_suspension_with_nothing_open_is_allowed(
    actor: Any, active: ProductResponse, shareholder_open_items: FakeOpenItemsReader
) -> None:
    assert change(actor, active, "INACTIVE").status == "INACTIVE"
    assert shareholder_open_items.calls == [CODE]


def test_suspension_with_customer_positions_is_rejected_with_409(
    actor: Any, active: ProductResponse, shareholder_open_items: FakeOpenItemsReader
) -> None:
    shareholder_open_items.items[CODE] = ProductOpenItems(0, 3, Decimal("150"), Decimal(0))

    with pytest.raises(ConflictError) as error:
        change(actor, active, "INACTIVE")

    assert error.value.code == "product_has_open_items"
    assert error.value.details == {"open_items": ["customer_positions"]}
    assert "3 clientes com posição" in error.value.message
    assert Product.objects.get().status == "ACTIVE"


def test_glina_inventory_alone_blocks_suspension(
    actor: Any, active: ProductResponse, shareholder_open_items: FakeOpenItemsReader
) -> None:
    """Pedaços da própria Glina, sem cliente, também impedem."""
    shareholder_open_items.items[CODE] = ProductOpenItems(0, 0, Decimal(0), Decimal("700"))

    with pytest.raises(ConflictError) as error:
        change(actor, active, "INACTIVE")

    assert error.value.details == {"open_items": ["glina_inventory"]}


def test_positions_and_pending_operations_are_both_reported(
    actor: Any, active: ProductResponse, shareholder_open_items: FakeOpenItemsReader
) -> None:
    """Com posição e operação em aberto, a recusa cita as duas de uma vez."""
    shareholder_open_items.items[CODE] = ProductOpenItems(2, 3, Decimal("150"), Decimal("700"))

    with pytest.raises(ConflictError) as error:
        change(actor, active, "CLOSED")

    assert error.value.details == {
        "open_items": ["pending_operations", "customer_positions", "glina_inventory"]
    }
    assert error.value.message == (
        "Não é possível encerrar o produto GLINA-USD-01: 2 operações aguardando liquidação; "
        "3 clientes com posição (150,00000000); estoque da Glina de 700,00000000."
    )
    assert Product.objects.get().status == "ACTIVE"
    assert not ProductChange.objects.filter(changes__status=["ACTIVE", "CLOSED"]).exists()


def test_shareholder_unavailable_blocks_suspension(
    actor: Any, active: ProductResponse, shareholder_open_items: FakeOpenItemsReader
) -> None:
    """Sem resposta do passivo, nunca suspende sem saber."""
    shareholder_open_items.unavailable = True

    with pytest.raises(DomainError) as error:
        change(actor, active, "INACTIVE")

    assert error.value.code == "open_items_unavailable"
    assert Product.objects.get().status == "ACTIVE"


def test_activation_does_not_ask_shareholder(
    actor: Any,
    product: ProductResponse,
    policy: PolicyResponse,
    published_mandate: MandateResponse,
    shareholder_open_items: FakeOpenItemsReader,
) -> None:
    """Ativar não depende do passivo."""
    shareholder_open_items.unavailable = True

    active = change(actor, product, "ACTIVE")

    assert active.status == "ACTIVE"
    assert shareholder_open_items.calls == []


def test_draft_product_closes_without_asking_shareholder(
    actor: Any, product: ProductResponse, shareholder_open_items: FakeOpenItemsReader
) -> None:
    shareholder_open_items.unavailable = True

    assert change(actor, product, "CLOSED").status == "CLOSED"
    assert shareholder_open_items.calls == []
