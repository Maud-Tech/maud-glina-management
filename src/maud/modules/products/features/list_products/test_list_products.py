from typing import Any

import pytest

from maud.modules.products.features.create_product.handler import CreateProductCommand
from maud.modules.products.features.create_product.handler import execute as create_product
from maud.modules.products.features.list_products.handler import ListProductsQuery, execute
from maud.modules.products.responses import MandateResponse, ProductResponse

pytestmark = pytest.mark.django_db


def test_lists_products_with_current_mandate_version_and_risk(
    actor: Any, product: ProductResponse, published_mandate: MandateResponse
) -> None:
    create_product(CreateProductCommand(actor_id=actor.id, code="AAA-01", name="Sem regulamento"))

    rows = execute(ListProductsQuery())

    assert [row.code for row in rows] == ["AAA-01", "GLINA-USD-01"]
    assert (rows[0].mandate_version, rows[0].risk_level) == (None, None)
    assert (rows[1].mandate_version, rows[1].risk_level) == (1, 2)


def test_filters_by_code_or_name_and_by_status(actor: Any, product: ProductResponse) -> None:
    create_product(CreateProductCommand(actor_id=actor.id, code="OUTRO", name="Outro produto"))

    assert [row.code for row in execute(ListProductsQuery(search="conservador"))] == [
        "GLINA-USD-01"
    ]
    assert [row.code for row in execute(ListProductsQuery(search="outr"))] == ["OUTRO"]
    assert execute(ListProductsQuery(status="ACTIVE")) == []


def test_search_finds_by_policy_number_and_insurer(
    actor: Any, product: ProductResponse, policy: Any
) -> None:
    create_product(CreateProductCommand(actor_id=actor.id, code="OUTRO", name="Outro produto"))

    assert [row.code for row in execute(ListProductsQuery(search="ap-0001"))] == ["GLINA-USD-01"]
    assert [row.code for row in execute(ListProductsQuery(search="exemplo"))] == ["GLINA-USD-01"]


def test_draft_product_tells_why_it_does_not_accept_operations(product: ProductResponse) -> None:
    [row] = execute(ListProductsQuery())

    assert row.accepts_operations is False
    assert row.operation_blockers == [
        "product_not_active",
        "policy_missing",
        "mandate_not_in_force",
    ]
