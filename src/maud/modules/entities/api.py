"""Consultas públicas de cadastros para os módulos consumidores."""

from typing import Any, cast

from django.db.models import QuerySet

from maud.modules.entities.events import CurrencySavedHandler, register_currency_saved_handler
from maud.modules.entities.features.ensure_registration.handler import (
    CompanyData,
    EnsuredRegistration,
    ensure_company,
    ensure_country,
    ensure_currency,
)
from maud.modules.entities.models import Country, Currency, Entity

__all__ = [
    "CompanyData",
    "CurrencySavedHandler",
    "EnsuredRegistration",
    "ensure_company",
    "ensure_country",
    "ensure_currency",
    "reference_queryset",
    "register_currency_saved_handler",
]


def reference_queryset(kind: str) -> QuerySet[Any]:
    """Referências cadastrais; identidade central, nunca detalhes de pessoa/empresa."""
    registry: dict[str, Any] = {"country": Country, "currency": Currency, "entity": Entity}
    return cast(QuerySet[Any], registry[kind].objects.all().order_by("pk"))
