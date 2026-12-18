"""Versão de teste da PTAX: devolve as cotações informadas, sem internet."""

from collections.abc import Mapping
from datetime import date

from maud.integration.adapters.quotes import DailyQuote, QuoteSourceError


class FakePtaxClient:
    def __init__(
        self, rates: Mapping[str, tuple[DailyQuote, ...]], *, failing: frozenset[str] = frozenset()
    ) -> None:
        self._rates = rates
        self._failing = failing
        self.calls: list[tuple[str, date, date]] = []

    def closing_rates(self, currency: str, start: date, end: date) -> tuple[DailyQuote, ...]:
        self.calls.append((currency, start, end))
        if currency in self._failing:
            raise QuoteSourceError("BCB PTAX indisponível")
        return tuple(q for q in self._rates.get(currency, ()) if start <= q.on <= end)
