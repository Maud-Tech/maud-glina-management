"""Extensões síncronas para fatos cadastrais consumidos por módulos superiores."""

from collections.abc import Callable

CurrencySavedHandler = Callable[[str], None]
_currency_saved_handlers: list[CurrencySavedHandler] = []


def register_currency_saved_handler(handler: CurrencySavedHandler) -> None:
    if handler not in _currency_saved_handlers:
        _currency_saved_handlers.append(handler)


def notify_currency_saved(currency_code: str) -> None:
    for handler in _currency_saved_handlers:
        handler(currency_code)
