"""Leitores de sistemas de fora que os módulos usam na hora. Superfície pública para `config/`.

Hoje só o passivo: o que está em aberto num produto, antes de inativar, encerrar ou expirar
(ADR 0015).
"""

from django.conf import settings

from maud.integration.adapters.shareholder.client import ShareholderOpenItemsReader


def build_open_items_reader() -> ShareholderOpenItemsReader:
    return ShareholderOpenItemsReader(
        settings.SHAREHOLDER_API_URL,
        settings.SHAREHOLDER_API_KEY,
        settings.SHAREHOLDER_API_TIMEOUT_SECONDS,
    )
