"""Fixtures dos testes do módulo providers: relógio fixo, quem opera e empresas."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from django.apps import apps

from maud.shared.clock import FixedClock, use_clock

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def clock() -> Iterator[FixedClock]:
    with use_clock(FixedClock(NOW)) as fixed:
        assert isinstance(fixed, FixedClock)
        yield fixed


@pytest.fixture
def actor(db: None, django_user_model: Any) -> Any:
    return django_user_model.objects.create_user("operadora")


def entity(kind: str, name: str) -> Any:
    return apps.get_model("entities", "Entity").objects.create(entity_kind=kind, display_name=name)


@pytest.fixture
def bank(db: None) -> Any:
    return entity("COMPANY", "Banco Custódia")


@pytest.fixture
def insurer(db: None) -> Any:
    return entity("COMPANY", "Seguradora Exemplo")


@pytest.fixture
def person(db: None) -> Any:
    return entity("PERSON", "Pessoa Exemplo")
