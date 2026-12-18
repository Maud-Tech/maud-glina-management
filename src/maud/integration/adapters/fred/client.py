"""FRED (Federal Reserve Bank of St. Louis): séries diárias em CSV, público e sem chave.

Uma chamada por série ao download do gráfico (`fredgraph.csv`): com várias séries juntas o FRED
ignora o período pedido. Documentação: https://fred.stlouisfed.org/series/<ID> (ex.: SP500).
"""

import urllib.parse
from datetime import date

from maud.integration.adapters.fred.mapping import map_series_csv
from maud.integration.adapters.quotes import DailyQuote, http_get

FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"


class FredClient:
    def __init__(self, timeout_seconds: int = 20, base_url: str = FRED_CSV_URL) -> None:
        self._timeout_seconds = timeout_seconds
        self._base_url = base_url

    def series(
        self, series_ids: tuple[str, ...], start: date, end: date
    ) -> dict[str, tuple[DailyQuote, ...]]:
        return {series_id: self._one(series_id, start, end) for series_id in series_ids}

    def _one(self, series_id: str, start: date, end: date) -> tuple[DailyQuote, ...]:
        query = urllib.parse.urlencode(
            {"id": series_id, "cosd": start.isoformat(), "coed": end.isoformat()}
        )
        body = http_get(
            f"{self._base_url}?{query}",
            accept="text/csv",
            timeout_seconds=self._timeout_seconds,
            source="FRED",
        )
        return tuple(q for q in map_series_csv(body, series_id) if start <= q.on <= end)
