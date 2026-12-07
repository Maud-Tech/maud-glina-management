from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.test import Client, override_settings

from maud.modules.products.features.list_policy_prices.handler import (
    ListPolicyPricesQuery,
    PolicyPriceRangeError,
    execute,
)
from maud.modules.products.models import PolicyPrice
from maud.modules.products.responses import PolicyResponse
from maud.modules.products.testing import TODAY
from maud.shared.errors import NotFoundError

pytestmark = pytest.mark.django_db
KEY = {"X-Api-Key": "price-range-test-key"}
URL = "/api/v1/policies/GLINA-USD-01/prices"


def save_price(
    policy: PolicyResponse,
    reference_date: date,
    version: int,
    unit_price: str,
    status: str = "PRELIMINARY",
) -> None:
    PolicyPrice.objects.create(
        policy_id=policy.id,
        reference_date=reference_date,
        version=version,
        unit_price=Decimal(unit_price),
        status=status,
    )


def query(start_date: date, end_date: date) -> ListPolicyPricesQuery:
    return ListPolicyPricesQuery("GLINA-USD-01", start_date, end_date)


def test_policy_price_range_returns_latest_version_for_each_date(
    policy: PolicyResponse,
) -> None:
    save_price(policy, TODAY - timedelta(days=1), 1, "9")
    save_price(policy, TODAY, 1, "10")
    save_price(policy, TODAY, 2, "11", "FINAL")

    result = execute(query(TODAY - timedelta(days=1), TODAY))

    assert [(item.reference_date, item.version, item.unit_price) for item in result.prices] == [
        (TODAY - timedelta(days=1), 1, Decimal("9")),
        (TODAY, 2, Decimal("11")),
    ]


def test_policy_price_range_is_inclusive_and_missing_dates_are_omitted(
    policy: PolicyResponse,
) -> None:
    save_price(policy, TODAY - timedelta(days=2), 1, "8")
    save_price(policy, TODAY, 1, "10")
    save_price(policy, TODAY + timedelta(days=1), 1, "99")

    result = execute(query(TODAY - timedelta(days=2), TODAY))

    assert [item.reference_date for item in result.prices] == [TODAY - timedelta(days=2), TODAY]


@pytest.mark.parametrize(
    ("start_date", "end_date", "code"),
    [
        (TODAY, TODAY - timedelta(days=1), "invalid_date_range"),
        (TODAY - timedelta(days=366), TODAY, "date_range_too_large"),
    ],
)
def test_invalid_policy_price_range_is_rejected_with_400(
    policy: PolicyResponse, start_date: date, end_date: date, code: str
) -> None:
    with pytest.raises(PolicyPriceRangeError) as error:
        execute(query(start_date, end_date))

    assert error.value.code == code


def test_unknown_policy_price_range_is_rejected_with_404() -> None:
    with pytest.raises(NotFoundError) as error:
        execute(ListPolicyPricesQuery("missing", TODAY, TODAY))

    assert error.value.code == "policy_not_found"


@override_settings(MAUD_API_KEYS=["price-range-test-key"])
def test_policy_price_range_endpoint_returns_contract(
    client: Client, policy: PolicyResponse
) -> None:
    save_price(policy, TODAY, 1, "10.25", "FINAL")
    response = client.get(
        URL,
        {"start_date": TODAY.isoformat(), "end_date": TODAY.isoformat()},
        headers=KEY,
    )

    assert response.status_code == 200
    assert response.json() == {
        "product_code": "GLINA-USD-01",
        "currency": "USD",
        "start_date": TODAY.isoformat(),
        "end_date": TODAY.isoformat(),
        "prices": [
            {
                "reference_date": TODAY.isoformat(),
                "unit_price": "10.250000000000",
                "version": 1,
                "status": "FINAL",
            }
        ],
    }


@override_settings(MAUD_API_KEYS=["price-range-test-key"])
def test_invalid_policy_price_range_endpoint_returns_400(
    client: Client, policy: PolicyResponse
) -> None:
    response = client.get(
        URL,
        {
            "start_date": TODAY.isoformat(),
            "end_date": (TODAY - timedelta(days=1)).isoformat(),
        },
        headers=KEY,
    )

    assert (response.status_code, response.json()["code"]) == (400, "invalid_date_range")
