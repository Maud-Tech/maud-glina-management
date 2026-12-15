"""Preferências visuais escolhidas no navegador."""

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

from maud.shared.presentation import (
    normalize_decimal_places,
    reset_decimal_places,
    set_decimal_places,
)

DECIMAL_PLACES_COOKIE = "decimal_places"


class DisplayPreferencesMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        token = set_decimal_places(
            normalize_decimal_places(request.COOKIES.get(DECIMAL_PLACES_COOKIE))
        )
        try:
            return self.get_response(request)
        finally:
            reset_decimal_places(token)
