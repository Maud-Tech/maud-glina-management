"""Testa o cliente da PTAX de verdade contra um servidor local (sem internet)."""

import json
import threading
import urllib.parse
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from maud.integration.adapters.bcb.client import BcbPtaxClient
from maud.integration.adapters.quotes import DailyQuote, QuoteSourceError

BODY = {
    "value": [
        {
            "cotacaoCompra": 5.568,
            "cotacaoVenda": 5.5686,
            "dataHoraCotacao": "2026-12-01 13:08:23.32688",
            "tipoBoletim": "Fechamento",
        },
        {
            "cotacaoCompra": 5.59,
            "cotacaoVenda": 5.5912,
            "dataHoraCotacao": "2026-12-02 13:03:17.77758",
            "tipoBoletim": "Fechamento",
        },
    ]
}


class FakeBcb:
    def __init__(self) -> None:
        self.status = 200
        self.body: bytes = json.dumps(BODY).encode()
        self.paths: list[str] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                fake.paths.append(self.path)
                self.send_response(fake.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(fake.body)))
                self.end_headers()
                self.wfile.write(fake.body)

            def log_message(self, *args: object) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/ptax"


@pytest.fixture
def bcb() -> Iterator[FakeBcb]:
    fake = FakeBcb()
    thread = threading.Thread(target=fake.server.serve_forever, daemon=True)
    thread.start()
    yield fake
    fake.server.shutdown()


def test_reads_closing_sell_rate_per_day(bcb: FakeBcb) -> None:
    client = BcbPtaxClient(timeout_seconds=2, base_url=bcb.url)

    quotes = client.closing_rates("USD", date(2026, 12, 1), date(2026, 12, 2))

    assert quotes == (
        DailyQuote(date(2026, 12, 1), Decimal("5.5686")),
        DailyQuote(date(2026, 12, 2), Decimal("5.5912")),
    )
    query = urllib.parse.unquote(bcb.paths[0])
    assert "@moeda='USD'" in query
    assert "@dataInicial='12-01-2026'" in query
    assert "tipoBoletim eq 'Fechamento'" in query


def test_unexpected_body_is_a_source_error(bcb: FakeBcb) -> None:
    bcb.body = b'{"erro": true}'

    with pytest.raises(QuoteSourceError, match="inválida"):
        BcbPtaxClient(base_url=bcb.url).closing_rates("USD", date(2026, 12, 1), date(2026, 12, 2))


def test_http_error_is_a_source_error(bcb: FakeBcb) -> None:
    bcb.status = 500

    with pytest.raises(QuoteSourceError, match="500"):
        BcbPtaxClient(base_url=bcb.url).closing_rates("USD", date(2026, 12, 1), date(2026, 12, 2))
