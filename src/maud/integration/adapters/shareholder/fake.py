"""Fake da leitura do que está em aberto no passivo, para testes sem rede.

Mora em `products/testing.py` (os testes do módulo não podem importar `integration`).
"""

from maud.modules.products.testing import NOTHING_OPEN, FakeOpenItemsReader

__all__ = ["NOTHING_OPEN", "FakeOpenItemsReader"]
