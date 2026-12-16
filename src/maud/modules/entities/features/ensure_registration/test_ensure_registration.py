"""Garantir cadastro: cria pela slice da tela o que falta, e só compara o que já existe."""

import pytest
from django.core.exceptions import ValidationError

from maud.modules.entities.features.ensure_registration.handler import (
    CompanyData,
    ensure_company,
    ensure_country,
    ensure_currency,
)
from maud.modules.entities.models import Country, Currency, Entity

pytestmark = pytest.mark.django_db

ACTOR = 1
COMPANY = CompanyData(
    display_name="Custodiante",
    legal_name="Custodiante Inc.",
    registration_country="US",
    registration_number="REG-1",
)


@pytest.fixture
def usd() -> Currency:
    currency = Currency.objects.create(code="USD", name="US Dollar", symbol="US$")
    Country.objects.create(code="US", name="United States", currency=currency)
    return currency


def test_missing_currency_is_created_active() -> None:
    done = ensure_currency("EUR", "Euro", "€", ACTOR)

    assert done.created
    assert Currency.objects.get(code="EUR").active


def test_existing_country_with_other_currency_is_reported_not_changed(usd: Currency) -> None:
    Currency.objects.create(code="BRL", name="Real", symbol="R$")

    done = ensure_country("US", "United States", "BRL", ACTOR)

    assert not done.created
    assert Country.objects.get(code="US").currency_id == "USD"
    assert done.differences == ("currency_id: gravado 'USD', arquivo 'BRL'",)


def test_company_is_found_by_country_and_registration_number(usd: Currency) -> None:
    first = ensure_company(COMPANY, ACTOR)
    again = ensure_company(COMPANY, ACTOR)

    assert first.created and not again.created
    assert again.id == first.id and again.differences == ()
    entity = Entity.objects.get(pk=first.id)
    assert entity.entity_kind == Entity.Kind.COMPANY
    assert entity.company_details.incorporation_country_id == "US"


def test_company_in_unknown_country_is_rejected_with_the_field() -> None:
    with pytest.raises(ValidationError, match="registration_country"):
        ensure_company(COMPANY, ACTOR)
