"""Preferências de apresentação da requisição, sem alterar valores de domínio."""

from contextvars import ContextVar, Token

DEFAULT_DECIMAL_PLACES = 2
MIN_DECIMAL_PLACES = 0
MAX_DECIMAL_PLACES = 12

_decimal_places: ContextVar[int] = ContextVar(
    "display_decimal_places", default=DEFAULT_DECIMAL_PLACES
)


def decimal_places() -> int:
    return _decimal_places.get()


def normalize_decimal_places(raw: object) -> int:
    try:
        value = int(str(raw))
    except (TypeError, ValueError):
        return DEFAULT_DECIMAL_PLACES
    return min(MAX_DECIMAL_PLACES, max(MIN_DECIMAL_PLACES, value))


def set_decimal_places(value: int) -> Token[int]:
    return _decimal_places.set(value)


def reset_decimal_places(token: Token[int]) -> None:
    _decimal_places.reset(token)
