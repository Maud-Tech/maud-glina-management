"""Cliente HTTP do app de passivo: só a leitura do que está em aberto num produto (ADR 0015)."""

import json
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation
from typing import Any

from maud.modules.products.api import OpenItemsReadError, ProductOpenItems


class ShareholderOpenItemsReader:
    def __init__(self, base_url: str, api_key: str, timeout_seconds: int = 5) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout_seconds = timeout_seconds

    def get_open_items(self, product_code: str) -> ProductOpenItems:
        if not self._base_url or not self._api_key:
            raise OpenItemsReadError("SHAREHOLDER_API_URL ou SHAREHOLDER_API_KEY não configurado")
        code = urllib.parse.quote(product_code, safe="")
        request = urllib.request.Request(
            f"{self._base_url}/api/v1/products/{code}/open-items",
            headers={"Accept": "application/json", "X-Api-Key": self._api_key},
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_seconds) as response:
                body = response.read()
                status = response.status
        except urllib.error.HTTPError as error:
            raise OpenItemsReadError(f"Passivo respondeu {error.code}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            raise OpenItemsReadError("Passivo indisponível") from error
        if status != 200:
            raise OpenItemsReadError(f"Passivo respondeu {status}")
        return map_open_items_response(body, product_code)


def map_open_items_response(body: bytes, product_code: str) -> ProductOpenItems:
    try:
        payload: Any = json.loads(body)
        if not isinstance(payload, dict) or payload["product_code"] != product_code:
            raise ValueError
        pending = payload["pending_operations"]["count"]
        customers = payload["customer_positions"]["customers"]
        if not isinstance(pending, int) or not isinstance(customers, int):
            raise ValueError
        if isinstance(pending, bool) or isinstance(customers, bool):
            raise ValueError
        items = ProductOpenItems(
            pending_operations=pending,
            customers=customers,
            customer_quantity=Decimal(payload["customer_positions"]["quantity"]),
            glina_quantity=Decimal(payload["glina_inventory"]["quantity"]),
        )
    except (KeyError, TypeError, ValueError, InvalidOperation, json.JSONDecodeError) as error:
        raise OpenItemsReadError("Resposta do passivo inválida") from error
    if (
        min(items.pending_operations, items.customers) < 0
        or not items.customer_quantity.is_finite()
        or not items.glina_quantity.is_finite()
    ):
        raise OpenItemsReadError("Resposta do passivo inválida")
    return items
