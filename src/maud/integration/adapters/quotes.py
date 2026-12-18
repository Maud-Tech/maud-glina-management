"""Tipos comuns às fontes públicas de cotação (BCB, FRED): um valor de fechamento por dia."""

import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

USER_AGENT = "maud-glina-management/1.0"


@dataclass(frozen=True)
class DailyQuote:
    on: date
    value: Decimal


class QuoteSourceError(Exception):
    """Fonte fora do ar, resposta diferente do esperado ou valor inválido."""


def http_get(url: str, *, accept: str, timeout_seconds: int, source: str) -> bytes:
    request = urllib.request.Request(
        url, headers={"Accept": accept, "User-Agent": USER_AGENT}, method="GET"
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            body: bytes = response.read()
            status = response.status
    except urllib.error.HTTPError as error:
        raise QuoteSourceError(f"{source} respondeu {error.code}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise QuoteSourceError(f"{source} indisponível") from error
    if status != 200:
        raise QuoteSourceError(f"{source} respondeu {status}")
    return body
