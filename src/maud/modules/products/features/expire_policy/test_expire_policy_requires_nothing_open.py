"""Expirar a apólice de produto ativo ou inativo só com nada em aberto no passivo (ADR 0015)."""

from decimal import Decimal
from typing import Any

import pytest

from maud.modules.products.api import ProductOpenItems
from maud.modules.products.features.change_product_status.handler import (
    ChangeProductStatusCommand,
)
from maud.modules.products.features.change_product_status.handler import (
    execute as change_status,
)
from maud.modules.products.features.expire_policy.handler import ExpirePolicyCommand, execute
from maud.modules.products.models import Policy, Product
from maud.modules.products.responses import MandateResponse, PolicyResponse, ProductResponse
from maud.modules.products.testing import FakeOpenItemsReader
from maud.shared.errors import ConflictError, DomainError

pytestmark = pytest.mark.django_db
CODE = "GLINA-USD-01"


@pytest.fixture
def active(
    actor: Any, product: ProductResponse, policy: PolicyResponse, published_mandate: MandateResponse
) -> ProductResponse:
    return change_status(
        ChangeProductStatusCommand(actor_id=actor.id, product_id=product.id, status="ACTIVE")
    )


def test_expiring_with_open_items_is_rejected_and_nothing_changes(
    actor: Any,
    active: ProductResponse,
    policy: PolicyResponse,
    shareholder_open_items: FakeOpenItemsReader,
) -> None:
    shareholder_open_items.items[CODE] = ProductOpenItems(1, 2, Decimal("10"), Decimal(0))

    with pytest.raises(ConflictError) as error:
        execute(ExpirePolicyCommand(actor_id=actor.id, policy_id=policy.id))

    assert error.value.code == "product_has_open_items"
    assert error.value.details == {"open_items": ["pending_operations", "customer_positions"]}
    assert error.value.message.startswith(
        "Não é possível expirar a apólice do produto GLINA-USD-01: 1 operação"
    )
    assert Policy.objects.get().status == "ACTIVE"
    assert Product.objects.get().status == "ACTIVE"


def test_expiring_with_shareholder_unavailable_is_rejected(
    actor: Any,
    active: ProductResponse,
    policy: PolicyResponse,
    shareholder_open_items: FakeOpenItemsReader,
) -> None:
    shareholder_open_items.unavailable = True

    with pytest.raises(DomainError) as error:
        execute(ExpirePolicyCommand(actor_id=actor.id, policy_id=policy.id))

    assert error.value.code == "open_items_unavailable"
    assert Policy.objects.get().status == "ACTIVE"


def test_expiring_policy_of_draft_product_does_not_ask_shareholder(
    actor: Any, policy: PolicyResponse, shareholder_open_items: FakeOpenItemsReader
) -> None:
    shareholder_open_items.unavailable = True

    assert execute(ExpirePolicyCommand(actor_id=actor.id, policy_id=policy.id)).status == "EXPIRED"
    assert shareholder_open_items.calls == []
