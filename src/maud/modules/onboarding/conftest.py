"""Fixtures dos testes do módulo onboarding.

Moeda, seguradora e custodiante são de outros módulos: entram pelo `apps.get_model`.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from django.apps import apps

from maud.shared.clock import FixedClock, use_clock

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
TODAY = NOW.date()


@pytest.fixture(autouse=True)
def clock() -> Iterator[FixedClock]:
    with use_clock(FixedClock(NOW)) as fixed:
        assert isinstance(fixed, FixedClock)
        yield fixed


def _company(name: str) -> Any:
    return apps.get_model("entities", "Entity").objects.create(
        entity_kind="COMPANY", display_name=name
    )


@pytest.fixture
def usd(db: None) -> Any:
    return apps.get_model("entities", "Currency").objects.create(
        code="USD", name="US Dollar", symbol="US$"
    )


@pytest.fixture
def insurer(db: None) -> Any:
    return _company("Seguradora Exemplo")


@pytest.fixture
def custodian(db: None) -> Any:
    return apps.get_model("providers", "ServiceProvider").objects.create(
        entity=_company("Banco Custódia"), roles=["CUSTODIAN"]
    )
