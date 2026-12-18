"""Importar o fechamento diário de câmbio e índices do exterior. Slice de COMANDO (job).

Fontes públicas, sem chave:
    - BCB PTAX (venda, boletim de fechamento): USD e EUR em BRL, gravados como preço do ativo
      de caixa da moeda (ADR 0019/0020: BRL é o pivô; EUR/USD sai do cruzamento)
    - FRED: índices, gravados como preço do ativo cadastrado com o identificador INTERNAL

Passo a passo:
    1. câmbio: para cada moeda com ativo de caixa, busca a PTAX do período
    2. índices: só busca as séries cujo ativo está cadastrado (uma chamada só ao FRED)
    3. grava pela fachada de assets: o que falta entra, o que existe só é comparado

Uma fonte fora do ar não impede a outra; tudo vai para o relatório. Rodar de novo o mesmo
período não duplica nada.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

from maud.integration.adapters.quotes import DailyQuote, QuoteSourceError
from maud.modules.assets.api import (
    MarketPrice,
    asset_id_by_identifier,
    asset_views,
    cash_asset_id,
    record_market_prices,
)

BRL = "BRL"
PTAX_CURRENCIES = ("USD", "EUR")


@dataclass(frozen=True)
class IndexSeries:
    identifier: str  # identificador INTERNAL do ativo do índice
    fred_series: str  # série no FRED
    name: str


INDEX_SERIES = (
    IndexSeries("SPX", "SP500", "S&P 500"),
    IndexSeries("CCMP", "NASDAQCOM", "Nasdaq Composite"),
    IndexSeries("INDU", "DJIA", "Dow Jones Industrial Average"),
    IndexSeries("SOFRINDX", "SOFRINDEX", "SOFR Index"),
)


class PtaxSource(Protocol):
    def closing_rates(self, currency: str, start: date, end: date) -> tuple[DailyQuote, ...]: ...


class SeriesSource(Protocol):
    def series(
        self, series_ids: tuple[str, ...], start: date, end: date
    ) -> dict[str, tuple[DailyQuote, ...]]: ...


@dataclass
class ImportReport:
    created: int = 0
    existing: int = 0
    differences: list[str] = field(default_factory=list)
    not_registered: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"{self.created} novos, {self.existing} já existiam, "
            f"{len(self.differences)} diferentes, sem cadastro: {self.not_registered or '-'}, "
            f"falhas: {self.failures or '-'}"
        )


def _record(report: ImportReport, source: str, prices: Iterable[MarketPrice]) -> None:
    batch = tuple(prices)
    if not batch:
        return
    try:
        recorded = record_market_prices(batch)
    except ValueError as error:
        report.failures.append(f"{source}: {error}")
        return
    report.created += recorded.created
    report.existing += recorded.existing
    report.differences.extend(recorded.differences)


def execute(ptax: PtaxSource, fred: SeriesSource, start: date, end: date) -> ImportReport:
    report = ImportReport()

    # 1. Câmbio: PTAX de fechamento, preço do ativo de caixa em BRL
    fx: list[MarketPrice] = []
    for currency in PTAX_CURRENCIES:
        asset_id = cash_asset_id(currency)
        if asset_id is None:
            report.not_registered.append(f"caixa {currency}")
            continue
        try:
            quotes = ptax.closing_rates(currency, start, end)
        except QuoteSourceError as error:
            report.failures.append(f"PTAX {currency}: {error}")
            continue
        fx.extend(MarketPrice(asset_id, q.on, q.value, BRL) for q in quotes)
    _record(report, "câmbio", fx)

    # 2. Índices: só os cadastrados, numa chamada
    registered = {}
    for index in INDEX_SERIES:
        asset_id = asset_id_by_identifier("INTERNAL", index.identifier)
        if asset_id is None:
            report.not_registered.append(f"índice {index.identifier}")
        else:
            registered[index.fred_series] = asset_id
    if not registered:
        return report
    try:
        series = fred.series(tuple(registered), start, end)
    except QuoteSourceError as error:
        report.failures.append(f"FRED: {error}")
        return report

    # 3. Índice cotado na moeda do próprio ativo
    views = asset_views(set(registered.values()))
    _record(
        report,
        "índices",
        (
            MarketPrice(asset_id, q.on, q.value, views[asset_id].currency)
            for fred_series, asset_id in registered.items()
            for q in series.get(fred_series, ())
        ),
    )
    return report
