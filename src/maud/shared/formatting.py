"""Formatação brasileira para as telas: números, valores, datas e horários. Só texto, sem regra."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from maud.shared.presentation import decimal_places

EMPTY = "—"


def number(value: Decimal | int | None, places: int | None = None) -> str:
    """1234.5 → "1.234,50"."""
    if value is None:
        return EMPTY
    places = decimal_places()
    text = f"{Decimal(value):,.{places}f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def trimmed(value: Decimal | None) -> str:
    """Sem zeros sobrando à direita: 3.50 → "3,5"; 0.080000 → "0,08"; vazio → ""."""
    if value is None:
        return ""
    return format(value.normalize(), "f").replace(".", ",")


def money(currency: str, value: Decimal | None) -> str:
    return EMPTY if value is None else f"{currency} {number(value)}"


def day(value: date | datetime | None) -> str:
    if value is None:
        return EMPTY
    if isinstance(value, datetime):
        value = timezone.localtime(value).date()
    return value.strftime("%d/%m/%Y")


def moment(value: datetime) -> tuple[str, str]:
    """Data e hora locais, separadas: ("30/11/2026", "14:02")."""
    local = timezone.localtime(value)
    return local.strftime("%d/%m/%Y"), local.strftime("%H:%M")


def parse_decimal(raw: str) -> Decimal | None:
    """Aceita "2,50", "2.50" e "10.000,00". Vazio vira None. Inválido levanta ValueError."""
    text = raw.strip().replace(" ", "")
    if not text:
        return None
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return Decimal(text)
    except InvalidOperation:
        raise ValueError(raw) from None
