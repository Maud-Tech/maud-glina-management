"""O QUE roda QUANDO. O código de cada job mora no módulo dono, exposto pelo jobs.py dele."""

from datetime import timedelta

from maud.integration import jobs as integration_jobs
from maud.jobs.scheduler import Job, daily_at
from maud.modules.accounts import jobs as accounts_jobs
from maud.modules.positions import jobs as positions_jobs

JOBS: list[Job] = [
    Job(
        "positions.process_queued_runs",
        timedelta(seconds=1),
        positions_jobs.process_queued_runs,
    ),
    Job("integration.dispatch_outbox", timedelta(seconds=10), integration_jobs.dispatch_outbox),
    # Horário fixo: todo dia às 6h (Brasília), revendo a última semana útil sem substituir nada.
    Job("integration.import_market_prices", daily_at(6), integration_jobs.import_market_prices),
    Job(
        "accounts.close_accounts_of_expired_policies",
        timedelta(hours=1),
        accounts_jobs.close_accounts_of_expired_policies,
    ),
]
