"""Leitura, na hora, do que está em aberto no app de passivo (ADR 0015).

Único dado externo que o módulo lê: antes de inativar, encerrar ou expirar. O adapter fica em
`integration/adapters/shareholder/` e é ligado em `config/api.py`.
"""

from typing import Protocol

from maud.modules.products.domain.open_items import ProductOpenItems


class OpenItemsReadError(RuntimeError):
    """O passivo não respondeu, ou respondeu fora do contrato."""


class OpenItemsReader(Protocol):
    def get_open_items(self, product_code: str) -> ProductOpenItems: ...


_reader: OpenItemsReader | None = None


def configure_open_items_reader(reader: OpenItemsReader) -> None:
    global _reader
    _reader = reader


def get_open_items_reader() -> OpenItemsReader:
    if _reader is None:
        raise RuntimeError("OpenItemsReader não configurado")
    return _reader
