"""CSV do FRED → fechamentos diários de uma série. Dia sem valor (feriado) vem vazio ou "."."""

import csv
import io
from datetime import date
from decimal import Decimal, InvalidOperation

from maud.integration.adapters.quotes import DailyQuote, QuoteSourceError


def map_series_csv(body: bytes, series_id: str) -> tuple[DailyQuote, ...]:
    try:
        reader = csv.reader(io.StringIO(body.decode("utf-8-sig")))
        header = next(reader)
        if header[1:] != [series_id]:
            raise ValueError(f"colunas inesperadas: {header[:3]}")
        quotes: list[DailyQuote] = []
        for row in reader:
            if not row or row[1].strip() in {"", "."}:
                continue
            on, value = date.fromisoformat(row[0]), Decimal(row[1])
            if not value.is_finite() or value <= 0:
                raise ValueError(f"{series_id} {on}: valor {row[1]}")
            quotes.append(DailyQuote(on, value))
    except UnicodeDecodeError as error:
        raise QuoteSourceError("Resposta do FRED não é CSV") from error
    except (StopIteration, IndexError, ValueError, InvalidOperation) as error:
        raise QuoteSourceError(f"Resposta do FRED inválida: {error}") from error
    return tuple(quotes)
