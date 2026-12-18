"""Versão de teste do FRED: devolve as séries informadas, sem internet."""

from collections.abc import Mapping
from datetime import date

from maud.integration.adapters.quotes import DailyQuote, QuoteSourceError


class FakeFredClient:
    def __init__(
        self, series_values: Mapping[str, tuple[DailyQuote, ...]], *, failing: bool = False
    ) -> None:
        self._series = series_values
        self._failing = failing
        self.calls: list[tuple[tuple[str, ...], date, date]] = []

    def series(
        self, series_ids: tuple[str, ...], start: date, end: date
    ) -> dict[str, tuple[DailyQuote, ...]]:
        self.calls.append((series_ids, start, end))
        if self._failing:
            raise QuoteSourceError("FRED indisponível")
        return {
            series: tuple(q for q in self._series.get(series, ()) if start <= q.on <= end)
            for series in series_ids
        }
