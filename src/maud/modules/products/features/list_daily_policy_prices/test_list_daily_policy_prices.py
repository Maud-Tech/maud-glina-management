from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.test import override_settings

from maud.modules.products.features.get_policy_price.handler import (
    GetPolicyPriceQuery,
)
from maud.modules.products.features.get_policy_price.handler import (
    execute as single_day_price,
)
from maud.modules.products.features.list_daily_policy_prices.handler import (
    DailyPriceRangeError,
    ListDailyPolicyPricesQuery,
    execute,
)
from maud.modules.products.models import PolicyPrice
from maud.modules.products.responses import PolicyResponse
from maud.shared.errors import DomainError, NotFoundError
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db
CODE = "GLINA-USD-01"
D1 = date(2026, 12, 1)


def saved_price(
    policy: PolicyResponse, reference_date: date, unit_price: str, *, version: int = 1
) -> PolicyPrice:
    return PolicyPrice.objects.create(
        policy_id=policy.id,
        reference_date=reference_date,
        version=version,
        unit_price=Decimal(unit_price),
        status="PRELIMINARY",
    )


def query(start: date, end: date, currency: str = "USD") -> ListDailyPolicyPricesQuery:
    return ListDailyPolicyPricesQuery(CODE, currency, start, end)


def test_each_day_gets_latest_price_up_to_that_day(policy: PolicyResponse) -> None:
    """O preço de antes do período vale até chegar um novo, dentro do período."""
    saved_price(policy, D1 - timedelta(days=10), "11")
    saved_price(policy, D1 + timedelta(days=2), "12")

    result = execute(query(D1, D1 + timedelta(days=3)))

    assert [(item.on, item.unit_price, item.reference_date) for item in result.prices] == [
        (D1, Decimal("11"), D1 - timedelta(days=10)),
        (D1 + timedelta(days=1), Decimal("11"), D1 - timedelta(days=10)),
        (D1 + timedelta(days=2), Decimal("12"), D1 + timedelta(days=2)),
        (D1 + timedelta(days=3), Decimal("12"), D1 + timedelta(days=2)),
    ]
    assert not any(item.is_default for item in result.prices)


def test_highest_version_of_a_day_wins(policy: PolicyResponse) -> None:
    saved_price(policy, D1, "11", version=1)
    saved_price(policy, D1, "11.5", version=2)

    [item] = execute(query(D1, D1)).prices

    assert (item.unit_price, item.version) == (Decimal("11.5"), 2)


def test_days_before_first_price_use_default_flagged(policy: PolicyResponse) -> None:
    saved_price(policy, D1 + timedelta(days=1), "12")

    first, second = execute(query(D1, D1 + timedelta(days=1))).prices

    assert (first.unit_price, first.is_default, first.version) == (Decimal("10"), True, None)
    assert (first.status, first.reference_date) == ("PRELIMINARY", D1)
    assert (second.unit_price, second.is_default) == (Decimal("12"), False)


@override_settings(ENABLE_DEFAULT_POLICY_PRICE=False)
def test_days_without_price_and_default_off_return_404(policy: PolicyResponse) -> None:
    with pytest.raises(NotFoundError) as error:
        execute(query(D1, D1))

    assert error.value.code == "price_not_available"


def test_each_day_matches_single_day_price(policy: PolicyResponse) -> None:
    """Mesma regra da consulta de um dia: nenhum dia pode sair diferente."""
    saved_price(policy, D1 - timedelta(days=3), "9.5")
    saved_price(policy, D1 + timedelta(days=4), "10.25", version=1)
    saved_price(policy, D1 + timedelta(days=4), "10.75", version=2)
    saved_price(policy, D1 + timedelta(days=9), "11")
    start, end = D1 - timedelta(days=6), D1 + timedelta(days=12)

    daily = execute(query(start, end)).prices

    assert len(daily) == (end - start).days + 1
    for item in daily:
        single = single_day_price(GetPolicyPriceQuery(CODE, "USD", item.on))
        assert (
            item.unit_price,
            item.reference_date,
            item.version,
            item.status,
            item.is_default,
        ) == (
            single.unit_price,
            single.reference_date,
            single.version,
            single.status,
            single.is_default,
        )


def test_currency_mismatch_is_rejected_with_422(policy: PolicyResponse) -> None:
    with pytest.raises(DomainError) as error:
        execute(query(D1, D1, currency="EUR"))

    assert error.value.code == "price_currency_mismatch"


def test_range_above_366_days_is_rejected_with_400(api: ApiClient, policy: PolicyResponse) -> None:
    with pytest.raises(DailyPriceRangeError) as error:
        execute(query(D1, D1 + timedelta(days=366)))
    assert error.value.code == "date_range_too_large"

    response = api.get(
        f"/policies/{CODE}/daily-prices",
        {"start_date": "2026-12-02", "end_date": "2026-12-01", "currency": "USD"},
    )
    assert (response.status_code, response.json()["code"]) == (400, "invalid_date_range")


def test_unknown_product_is_rejected_with_404(api: ApiClient) -> None:
    response = api.get(
        "/policies/NO-SUCH-CODE/daily-prices",
        {"start_date": "2026-12-01", "end_date": "2026-12-01", "currency": "USD"},
    )

    assert (response.status_code, response.json()["code"]) == (404, "policy_not_found")


def test_daily_prices_through_the_api(api: ApiClient, policy: PolicyResponse) -> None:
    saved_price(policy, D1, "11.250000000000")

    response = api.get(
        f"/policies/{CODE}/daily-prices",
        {"start_date": "2026-12-01", "end_date": "2026-12-02", "currency": "USD"},
    )

    assert response.status_code == 200
    body = response.json()
    assert [item["on"] for item in body["prices"]] == ["2026-12-01", "2026-12-02"]
    assert body["prices"][1]["unit_price"] == "11.250000000000"
