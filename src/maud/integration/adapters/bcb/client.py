"""Banco Central do Brasil, PTAX (Olinda, público e sem chave): fechamento oficial em BRL.

Documentação: https://dadosabertos.bcb.gov.br/dataset/dolar-americano-usd-todos-os-boletins-diarios
"""

import urllib.parse
from datetime import date

from maud.integration.adapters.bcb.mapping import map_ptax_closing
from maud.integration.adapters.quotes import DailyQuote, http_get

PTAX_URL = (
    "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
    "CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,dataFinalCotacao=@dataFinal)"
)


class BcbPtaxClient:
    def __init__(self, timeout_seconds: int = 20, base_url: str = PTAX_URL) -> None:
        self._timeout_seconds = timeout_seconds
        self._base_url = base_url

    def closing_rates(self, currency: str, start: date, end: date) -> tuple[DailyQuote, ...]:
        """PTAX de venda do boletim de fechamento: quantos BRL vale 1 unidade da moeda."""
        query = urllib.parse.urlencode(
            {
                "@moeda": f"'{currency}'",
                "@dataInicial": f"'{start:%m-%d-%Y}'",
                "@dataFinal": f"'{end:%m-%d-%Y}'",
                "$filter": "tipoBoletim eq 'Fechamento'",
                "$format": "json",
            },
            quote_via=urllib.parse.quote,
        )
        body = http_get(
            f"{self._base_url}?{query}",
            accept="application/json",
            timeout_seconds=self._timeout_seconds,
            source="BCB PTAX",
        )
        return map_ptax_closing(body)
