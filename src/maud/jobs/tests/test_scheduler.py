from datetime import UTC, datetime, timedelta

import pytest

from maud.jobs.scheduler import Job, Scheduler, daily_at
from maud.shared.clock import FixedClock

T0 = datetime(2026, 11, 23, 12, 0, tzinfo=UTC)


def test_runs_at_startup_then_only_on_interval() -> None:
    calls: list[str] = []
    clock = FixedClock(T0)
    scheduler = Scheduler([Job("a", timedelta(minutes=1), lambda: calls.append("a"))], clock)

    assert scheduler.run_due() == ["a"]
    clock.advance(timedelta(seconds=59))
    assert scheduler.run_due() == []
    clock.advance(timedelta(seconds=1))
    assert scheduler.run_due() == ["a"]
    assert calls == ["a", "a"]


def test_failing_job_does_not_stop_the_others() -> None:
    calls: list[str] = []

    def boom() -> None:
        raise RuntimeError("falhou")

    scheduler = Scheduler(
        [
            Job("boom", timedelta(minutes=1), boom),
            Job("ok", timedelta(minutes=1), lambda: calls.append("ok")),
        ],
        FixedClock(T0),
    )
    assert scheduler.run_due() == ["boom", "ok"]
    assert calls == ["ok"]


def test_duplicate_name_is_rejected() -> None:
    job = Job("a", timedelta(minutes=1), lambda: None)
    with pytest.raises(ValueError):
        Scheduler([job, job], FixedClock(T0))


def test_daily_job_runs_only_at_six_in_brasilia() -> None:
    calls: list[str] = []
    clock = FixedClock(datetime(2026, 12, 21, 12, 0, tzinfo=UTC))  # 9h em Brasília
    scheduler = Scheduler([Job("prices", daily_at(6), lambda: calls.append("x"))], clock)

    assert scheduler.run_due() == []  # não roda ao subir
    assert scheduler.next_runs()["prices"] == datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
    clock.advance(timedelta(hours=20, minutes=59))  # 05h59 do dia 22 em Brasília
    assert scheduler.run_due() == []
    clock.advance(timedelta(minutes=1))  # 06h00
    assert scheduler.run_due() == ["prices"]
    assert scheduler.run_due() == []  # o mesmo horário não roda duas vezes
    assert scheduler.next_runs()["prices"] == datetime(2026, 12, 23, 9, 0, tzinfo=UTC)
    assert calls == ["x"]
