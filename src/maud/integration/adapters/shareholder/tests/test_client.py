"""Testa o cliente HTTP de verdade contra um servidor local (sem internet)."""

import json
import threading
from collections.abc import Iterator
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from maud.integration.adapters.shareholder.client import ShareholderOpenItemsReader
from maud.modules.products.api import OpenItemsReadError, ProductOpenItems

BODY = {
    "product_code": "202612000001",
    "has_open_items": True,
    "pending_operations": {"count": 2, "operation_ids": []},
    "customer_positions": {"customers": 3, "quantity": "150.00000000", "reserved_quantity": "0"},
    "glina_inventory": {"quantity": "700.00000000"},
}


class FakeShareholder:
    def __init__(self) -> None:
        self.status = 200
        self.body: object = BODY
        self.paths: list[str] = []
        self.api_keys: list[str | None] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                fake.paths.append(self.path)
                fake.api_keys.append(self.headers.get("X-Api-Key"))
                data = json.dumps(fake.body).encode()
                self.send_response(fake.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args: object) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"


@pytest.fixture
def shareholder() -> Iterator[FakeShareholder]:
    fake = FakeShareholder()
    thread = threading.Thread(target=fake.server.serve_forever, daemon=True)
    thread.start()
    yield fake
    fake.server.shutdown()


def test_open_items_are_read_with_internal_key(shareholder: FakeShareholder) -> None:
    items = ShareholderOpenItemsReader(shareholder.url, "internal-key").get_open_items(
        "202612000001"
    )

    assert items == ProductOpenItems(2, 3, Decimal("150"), Decimal("700"))
    assert shareholder.paths == ["/api/v1/products/202612000001/open-items"]
    assert shareholder.api_keys == ["internal-key"]


def test_error_status_is_a_read_error(shareholder: FakeShareholder) -> None:
    shareholder.status = 503

    with pytest.raises(OpenItemsReadError):
        ShareholderOpenItemsReader(shareholder.url, "k").get_open_items("202612000001")


def test_response_for_another_product_is_a_read_error(shareholder: FakeShareholder) -> None:
    with pytest.raises(OpenItemsReadError):
        ShareholderOpenItemsReader(shareholder.url, "k").get_open_items("202612000002")


def test_response_out_of_contract_is_a_read_error(shareholder: FakeShareholder) -> None:
    shareholder.body = {"product_code": "202612000001", "has_open_items": False}

    with pytest.raises(OpenItemsReadError):
        ShareholderOpenItemsReader(shareholder.url, "k").get_open_items("202612000001")


def test_unreachable_shareholder_is_a_read_error() -> None:
    with pytest.raises(OpenItemsReadError):
        ShareholderOpenItemsReader("http://127.0.0.1:9", "k", 1).get_open_items("202612000001")


def test_missing_configuration_is_a_read_error() -> None:
    """Sem URL ou chave no .env: recusa (nunca suspende sem saber)."""
    with pytest.raises(OpenItemsReadError):
        ShareholderOpenItemsReader("", "").get_open_items("202612000001")
