from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from maud.modules.products.api import ProductOpenItems
from maud.modules.products.models import Product
from maud.modules.products.responses import ProductResponse
from maud.modules.products.testing import FakeOpenItemsReader

pytestmark = pytest.mark.django_db


def test_refused_suspension_shows_everything_open_on_screen(
    admin_client: Client,
    product: ProductResponse,
    policy: Any,
    published_mandate: Any,
    shareholder_open_items: FakeOpenItemsReader,
) -> None:
    url = f"/products/{product.id}/status/"
    admin_client.post(url, {"status": "ACTIVE"})
    shareholder_open_items.items[product.code] = ProductOpenItems(
        1, 3, Decimal("150"), Decimal("0")
    )

    response = admin_client.post(url, {"status": "INACTIVE"}, follow=True)

    page = response.content.decode()
    assert Product.objects.get().status == "ACTIVE"
    assert "1 operação aguardando liquidação" in page
    assert "3 clientes com posição" in page
