from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.test import Client, override_settings

from maud.modules.products.features.get_policy_price.handler import (
    GetPolicyPriceQuery,
    execute,
)
from maud.modules.products.models import PolicyPrice
from maud.modules.products.responses import PolicyResponse
from maud.modules.products.testing import TODAY
from maud.shared.errors import DomainError, NotFoundError

pytestmark = pytest.mark.django_db
URL = "/api/v1/policies/GLINA-USD-01/price"
KEY = {"X-Api-Key": "price-test-key"}


def saved_price(
    policy: PolicyResponse,
    *,
    reference_date: date = TODAY,
    version: int = 1,
    unit_price: Decimal = Decimal("11.250000000000"),
    status: str = "PRELIMINARY",
) -> PolicyPrice:
    return PolicyPrice.objects.create(
        policy_id=policy.id,
        reference_date=reference_date,
        version=version,
        unit_price=unit_price,
        status=status,
    )


def query(*, on: date = TODAY, currency: str = "USD") -> GetPolicyPriceQuery:
    return GetPolicyPriceQuery(product_code="GLINA-USD-01", currency=currency, on=on)


def test_policy_without_price_returns_temporary_preliminary_default(
    policy: PolicyResponse,
) -> None:
    result = execute(query())

    assert result.unit_price == Decimal("10.000000000000")
    assert (result.status, result.is_default, result.version) == ("PRELIMINARY", True, None)


@override_settings(ENABLE_DEFAULT_POLICY_PRICE=False)
def test_disabled_default_returns_price_not_available(policy: PolicyResponse) -> None:
    with pytest.raises(NotFoundError) as error:
        execute(query())

    assert error.value.code == "price_not_available"


def test_price_endpoint_returns_latest_version_on_or_before_date(
    policy: PolicyResponse,
) -> None:
    saved_price(policy, reference_date=TODAY - timedelta(days=1), unit_price=Decimal("9"))
    saved_price(policy, version=1, unit_price=Decimal("11"))
    saved_price(policy, version=2, unit_price=Decimal("12"), status="FINAL")
    saved_price(policy, reference_date=TODAY + timedelta(days=1), unit_price=Decimal("99"))

    result = execute(query())

    assert (result.unit_price, result.version, result.status, result.is_default) == (
        Decimal("12"),
        2,
        "FINAL",
        False,
    )


def test_price_endpoint_rejects_currency_mismatch(policy: PolicyResponse) -> None:
    with pytest.raises(DomainError) as error:
        execute(query(currency="BRL"))

    assert error.value.code == "price_currency_mismatch"


def test_price_endpoint_rejects_unknown_product_code() -> None:
    with pytest.raises(NotFoundError) as error:
        execute(GetPolicyPriceQuery("missing", "USD", TODAY))

    assert error.value.code == "policy_not_found"


def test_policy_price_rejects_non_positive_value(policy: PolicyResponse) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        saved_price(policy, unit_price=Decimal("0"))


def test_policy_price_rejects_unknown_status(policy: PolicyResponse) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        saved_price(policy, status="UNKNOWN")


def test_policy_price_is_unique_by_policy_date_and_version(policy: PolicyResponse) -> None:
    saved_price(policy)
    with pytest.raises(IntegrityError), transaction.atomic():
        saved_price(policy)


def test_policy_price_can_be_replaced_during_reprocessing(policy: PolicyResponse) -> None:
    price = saved_price(policy)
    PolicyPrice.objects.filter(pk=price.id).update(unit_price=Decimal("12"))
    assert PolicyPrice.objects.get(pk=price.id).unit_price == Decimal("12")
    PolicyPrice.objects.filter(pk=price.id).delete()
    assert not PolicyPrice.objects.filter(pk=price.id).exists()


@override_settings(MAUD_API_KEYS=["price-test-key"])
def test_price_endpoint_returns_contract(client: Client, policy: PolicyResponse) -> None:
    saved_price(policy, version=3, unit_price=Decimal("10.75"), status="FINAL")

    response = client.get(URL, {"on": TODAY.isoformat(), "currency": "USD"}, headers=KEY)

    assert response.status_code == 200
    assert response.json() == {
        "product_code": "GLINA-USD-01",
        "unit_price": "10.750000000000",
        "currency": "USD",
        "reference_date": TODAY.isoformat(),
        "version": 3,
        "status": "FINAL",
        "is_default": False,
    }


@override_settings(MAUD_API_KEYS=["price-test-key"])
def test_default_price_endpoint_returns_exactly_twelve_decimal_places(
    client: Client, policy: PolicyResponse
) -> None:
    response = client.get(URL, {"on": TODAY.isoformat(), "currency": "USD"}, headers=KEY)

    assert response.status_code == 200
    assert response.json()["unit_price"] == "10.000000000000"
