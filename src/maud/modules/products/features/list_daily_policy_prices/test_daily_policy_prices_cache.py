"""Preços do período em cache: a resposta é a mesma e um preço novo aparece na hora (ADR 0017)."""

from collections.abc import Iterator
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache

from maud.modules.products.features.list_daily_policy_prices.handler import execute
from maud.modules.products.features.list_daily_policy_prices.test_list_daily_policy_prices import (
    D1,
    query,
    saved_price,
)
from maud.modules.products.features.replace_policy_price.handler import (
    execute as replace_price,
)
from maud.modules.products.responses import PolicyResponse
from maud.shared.cache import redis_state

pytestmark = pytest.mark.django_db


@pytest.fixture
def memory_cache(settings: Any) -> Iterator[None]:
    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "test-daily-prices",
        }
    }
    cache.clear()
    redis_state.reset()
    yield
    cache.clear()


def test_cached_answer_is_identical_to_a_fresh_one(
    memory_cache: None, policy: PolicyResponse
) -> None:
    saved_price(policy, D1 + timedelta(days=1), "10.483920000000")
    period = query(D1, D1 + timedelta(days=3))

    first = execute(period)
    second = execute(period)

    assert second.model_dump(mode="json") == first.model_dump(mode="json")
    assert [item.is_default for item in second.prices] == [True, False, False, False]


@pytest.mark.django_db(transaction=True)
def test_new_price_shows_up_on_the_next_read(memory_cache: None, policy: PolicyResponse) -> None:
    """O processamento grava o preço do dia: a próxima consulta já traz o preço novo."""
    period = query(D1, D1)
    assert execute(period).prices[0].is_default is True

    replace_price(policy.id, D1, Decimal("12"))

    [item] = execute(period).prices
    assert (item.unit_price, item.is_default) == (Decimal("12"), False)


def test_errors_are_not_cached(memory_cache: None, policy: PolicyResponse) -> None:
    from maud.shared.errors import DomainError

    for _ in range(2):
        with pytest.raises(DomainError):
            execute(query(D1, D1, currency="BRL"))
