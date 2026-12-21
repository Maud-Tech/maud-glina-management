"""Agendador do Worker. Simples de propósito: sem Redis/Celery (ver docs/adr/0004).

- Uma instância só: `pg_try_advisory_lock`; a segunda instância sai com erro.
- Quando: intervalo (`timedelta`, roda ao subir e depois a cada intervalo) ou horário fixo
  (`CronTrigger` do APScheduler, como no MCore; não roda ao subir, só no horário).
- Cada job roda isolado: exceção num job é logada e não derruba os outros.
- Cada job abre a própria transação (é responsabilidade do job, não do agendador).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from apscheduler.triggers.cron import CronTrigger
from django.db import close_old_connections, connection

from maud.shared.clock import Clock

log = logging.getLogger(__name__)

WORKER_LOCK_KEY = 7_391_002  # chave fixa do advisory lock do Worker


class WorkerAlreadyRunningError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Job:
    name: str
    when: timedelta | CronTrigger
    run: Callable[[], object]

    def next_run(self, now: datetime, *, starting: bool = False) -> datetime:
        if isinstance(self.when, timedelta):
            return now if starting else now + self.when
        # Estritamente depois de agora: o mesmo horário nunca roda duas vezes.
        next_fire: datetime | None = self.when.get_next_fire_time(
            None, now + timedelta(microseconds=1)
        )
        if next_fire is None:
            raise ValueError(f"job {self.name}: horário sem próxima execução")
        return next_fire


def daily_at(hour: int, minute: int = 0, timezone: str = "America/Sao_Paulo") -> CronTrigger:
    """Todo dia no horário de Brasília (mesmo formato crontab do agendador do MCore)."""
    return CronTrigger.from_crontab(f"{minute} {hour} * * *", timezone=timezone)


class Scheduler:
    def __init__(self, jobs: Sequence[Job], clock: Clock) -> None:
        names = [job.name for job in jobs]
        if len(names) != len(set(names)):
            raise ValueError(f"jobs com nome repetido: {names}")
        self._jobs = list(jobs)
        self._clock = clock
        start = clock.now()
        self._next_run: dict[str, datetime] = {
            job.name: job.next_run(start, starting=True) for job in jobs
        }

    def next_runs(self) -> dict[str, datetime]:
        return dict(self._next_run)

    def run_due(self) -> list[str]:
        """Roda os jobs vencidos. Devolve os nomes que rodaram (com ou sem erro)."""
        ran: list[str] = []
        for job in self._jobs:
            now = self._clock.now()
            if now < self._next_run[job.name]:
                continue
            try:
                job.run()
            except Exception:
                log.exception("job %s falhou", job.name)
            self._next_run[job.name] = job.next_run(now)
            ran.append(job.name)
        return ran


def run_forever(
    jobs: Sequence[Job],
    clock: Clock,
    *,
    should_stop: Callable[[], bool] = lambda: False,
    sleep: Callable[[int], None] = time.sleep,
) -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [WORKER_LOCK_KEY])
        acquired = cursor.fetchone()
    if not acquired or not acquired[0]:
        raise WorkerAlreadyRunningError("outro Worker já está rodando (advisory lock ocupado)")

    scheduler = Scheduler(jobs, clock)
    log.info("worker iniciado com %d job(s): %s", len(jobs), [j.name for j in jobs])
    for name, when in scheduler.next_runs().items():
        log.info("próxima execução de %s: %s", name, when.isoformat())
    try:
        while not should_stop():
            close_old_connections()
            scheduler.run_due()
            sleep(1)
    finally:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_unlock(%s)", [WORKER_LOCK_KEY])
        log.info("worker parado")
