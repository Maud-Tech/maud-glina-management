"""Resposta da PTAX → fechamentos diários. Payload externo validado antes de seguir."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from maud.integration.adapters.quotes import DailyQuote, QuoteSourceError


class PtaxRow(BaseModel):
    model_config = ConfigDict(extra="ignore")

    sell_rate: Decimal = Field(alias="cotacaoVenda")
    quoted_at: str = Field(alias="dataHoraCotacao")
    bulletin_type: str = Field(alias="tipoBoletim")


class PtaxResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    value: list[PtaxRow]


def map_ptax_closing(body: bytes) -> tuple[DailyQuote, ...]:
    try:
        rows = PtaxResponse.model_validate_json(body).value
        quotes = {
            datetime.strptime(row.quoted_at[:10], "%Y-%m-%d").date(): row.sell_rate
            for row in rows
            if row.bulletin_type == "Fechamento"
        }
    except (ValidationError, ValueError) as error:
        raise QuoteSourceError("Resposta da PTAX inválida") from error
    if any(not value.is_finite() or value <= 0 for value in quotes.values()):
        raise QuoteSourceError("PTAX com cotação não positiva")
    return tuple(DailyQuote(on, value) for on, value in sorted(quotes.items()))
