"""Cache com invalidação por geração (ADR 0017): nunca devolve dado velho depois de gravar."""

import pickle
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from django.contrib.sessions.backends.db import SessionStore
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection, transaction
from pydantic import BaseModel

from maud.shared import cache as cache_module
from maud.shared.cache import (
    GENERATION_KEY,
    JsonSerializer,
    cached,
    current_generation,
    detect_writes,
    redis_state,
)
from maud.shared.models import IdempotencyRecord

pytestmark = pytest.mark.django_db


class Total(BaseModel):
    value: int


@pytest.fixture
def memory_cache(settings: Any) -> Iterator[None]:
    """Cache de memória só neste arquivo (um processo; em produção é o Redis)."""
    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "test-cache",
        }
    }
    cache.clear()
    redis_state.reset()
    yield
    cache.clear()


class Counter:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> Total:
        self.calls += 1
        return Total(value=IdempotencyRecord.objects.count())


class BrokenRedis:
    def __init__(self) -> None:
        self.attempts = 0

    def __getattr__(self, name: str) -> Callable[..., Any]:
        def fail(*args: object, **kwargs: object) -> None:
            self.attempts += 1
            raise ConnectionError("redis fora do ar")

        return fail


def read(counter: Callable[[], Total]) -> Total:
    return cached("test.total", {"scope": "x"}, Total, counter)


def record(key: str) -> None:
    IdempotencyRecord.objects.create(scope="test", key=key, request_hash="h")


def test_cached_value_is_reused_while_nothing_is_written(memory_cache: None) -> None:
    counter = Counter()

    assert read(counter) == read(counter) == Total(value=0)
    assert counter.calls == 1


@pytest.fixture
def bumps(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Conta as trocas de geração (o detector chama a função do módulo)."""
    calls: list[str] = []
    real = cache_module.bump_generation

    def spy() -> bool:
        calls.append("bump")
        return real()

    monkeypatch.setattr(cache_module, "bump_generation", spy)
    return calls


@pytest.mark.django_db(transaction=True)
def test_write_bumps_generation_and_next_read_is_fresh(memory_cache: None) -> None:
    counter = Counter()
    read(counter)

    record("a")

    assert read(counter) == Total(value=1)
    assert counter.calls == 2


@pytest.mark.django_db(transaction=True)
def test_many_writes_in_one_transaction_bump_once_after_commit(
    memory_cache: None, bumps: list[str]
) -> None:
    with transaction.atomic():
        record("a")
        record("b")
        assert bumps == []

    assert bumps == ["bump"]


@pytest.mark.django_db(transaction=True)
def test_rolled_back_transaction_does_not_bump(memory_cache: None, bumps: list[str]) -> None:
    with pytest.raises(RuntimeError), transaction.atomic():
        record("a")
        raise RuntimeError("desfaz")

    assert bumps == []


@pytest.mark.django_db(transaction=True)
def test_write_that_changes_no_row_keeps_the_cache(memory_cache: None, bumps: list[str]) -> None:
    IdempotencyRecord.objects.filter(scope="nobody").delete()

    assert bumps == []


@pytest.mark.django_db(transaction=True)
def test_session_write_does_not_bump_generation(memory_cache: None, bumps: list[str]) -> None:
    session = SessionStore()
    session["theme"] = "dark"
    session.save()

    assert bumps == []


@pytest.mark.django_db(transaction=True)
def test_raw_cte_write_is_detected(memory_cache: None, bumps: list[str]) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "WITH new AS (INSERT INTO shared_idempotencyrecord "
            "(id, scope, key, request_hash, created_at) "
            "VALUES (gen_random_uuid(), 'test', 'cte', 'h', now()) RETURNING id) "
            "SELECT count(*) FROM new"
        )

    assert bumps == ["bump"]


def test_detector_is_installed_on_the_connection() -> None:
    connection.ensure_connection()

    assert connection.execute_wrappers[0] is detect_writes


def test_failed_computation_is_not_cached(memory_cache: None) -> None:
    def fail() -> Total:
        raise LookupError("apólice não encontrada")

    with pytest.raises(LookupError):
        read(fail)

    counter = Counter()
    read(counter)
    assert counter.calls == 1


def test_redis_down_reads_straight_from_database_without_error(
    memory_cache: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cache_module, "cache", BrokenRedis())
    counter = Counter()

    assert read(counter) == read(counter) == Total(value=0)
    assert counter.calls == 2
    assert redis_state.missed_bump is True


def test_redis_back_bumps_generation_before_any_read(memory_cache: None) -> None:
    before = current_generation()
    redis_state.missed_bump = True

    read(Counter())

    assert current_generation() != before
    assert redis_state.missed_bump is False


def test_while_redis_is_down_the_process_does_not_retry_every_call(
    memory_cache: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = BrokenRedis()
    monkeypatch.setattr(cache_module, "cache", broken)
    for _ in range(5):
        read(Counter())

    assert broken.attempts == 1


def test_invalid_stored_value_is_discarded_and_recomputed(memory_cache: None) -> None:
    counter = Counter()
    read(counter)
    key = next(k for k in cache._cache if "test.total" in k)  # type: ignore[attr-defined]
    cache._cache[key] = pickle.dumps({"value": "não é número"})  # type: ignore[attr-defined]

    assert read(counter) == Total(value=0)
    assert counter.calls == 2


def test_values_are_json_and_pickle_is_refused() -> None:
    serializer = JsonSerializer()

    assert serializer.loads(serializer.dumps({"value": "1.50"})) == {"value": "1.50"}
    assert serializer.dumps(7) == 7
    with pytest.raises(ValueError):
        serializer.loads(pickle.dumps({"value": 1}))


def test_clear_cache_command_bumps_generation(memory_cache: None) -> None:
    before = current_generation()

    call_command("clear_cache")

    assert current_generation() != before
    assert cache.get(GENERATION_KEY) == current_generation()


def test_without_redis_nothing_is_stored() -> None:
    counter = Counter()

    read(counter)
    read(counter)

    assert counter.calls == 2
    assert cache_module.bump_generation() is True
