"""Testa o cliente do FRED de verdade contra um servidor local (sem internet)."""

import threading
import urllib.parse
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from maud.integration.adapters.fred.client import FredClient
from maud.integration.adapters.quotes import DailyQuote, QuoteSourceError

CSV = {
    "SP500": b"observation_date,SP500\n2026-12-15,6893.46\n2026-12-16,6974.08\n2026-12-17,\n"
    b"2026-12-18,.\n",
    "SOFRINDEX": b"observation_date,SOFRINDEX\n2026-12-16,1.27150454\n2026-12-17,1.27165217\n"
    b"2026-12-18,1.27179947\n",
}


class FakeFred:
    def __init__(self) -> None:
        self.status = 200
        self.body: bytes | None = None
        self.paths: list[str] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                fake.paths.append(self.path)
                series = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)["id"][0]
                body = fake.body if fake.body is not None else CSV[series]
                self.send_response(fake.status)
                self.send_header("Content-Type", "text/csv")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args: object) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/fredgraph.csv"


@pytest.fixture
def fred() -> Iterator[FakeFred]:
    fake = FakeFred()
    thread = threading.Thread(target=fake.server.serve_forever, daemon=True)
    thread.start()
    yield fake
    fake.server.shutdown()


def test_one_call_per_series_keeps_the_period_and_skips_days_without_value(
    fred: FakeFred,
) -> None:
    client = FredClient(timeout_seconds=2, base_url=fred.url)

    result = client.series(("SP500", "SOFRINDEX"), date(2026, 12, 16), date(2026, 12, 18))

    assert result["SP500"] == (DailyQuote(date(2026, 12, 16), Decimal("6974.08")),)
    assert [q.on.day for q in result["SOFRINDEX"]] == [16, 17, 18]
    assert len(fred.paths) == 2
    assert "id=SP500&cosd=2026-12-16&coed=2026-12-18" in fred.paths[0]


def test_columns_different_from_requested_series_are_a_source_error(fred: FakeFred) -> None:
    fred.body = b"observation_date,DJIA\n2026-12-16,47916.42\n"

    with pytest.raises(QuoteSourceError, match="colunas"):
        FredClient(base_url=fred.url).series(("SP500",), date(2026, 12, 16), date(2026, 12, 18))


def test_negative_value_is_a_source_error(fred: FakeFred) -> None:
    fred.body = b"observation_date,SP500\n2026-12-16,-1\n"

    with pytest.raises(QuoteSourceError):
        FredClient(base_url=fred.url).series(("SP500",), date(2026, 12, 16), date(2026, 12, 18))


def test_body_that_is_not_text_is_a_source_error(fred: FakeFred) -> None:
    fred.body = b"We\x92re sorry"

    with pytest.raises(QuoteSourceError, match="não é CSV"):
        FredClient(base_url=fred.url).series(("SP500",), date(2026, 12, 16), date(2026, 12, 18))
