"""O QUE roda QUANDO. O código de cada job mora no módulo dono, exposto pelo jobs.py dele."""

from datetime import timedelta

from maud.integration import jobs as integration_jobs
from maud.jobs.scheduler import Job
from maud.modules.accounts import jobs as accounts_jobs

JOBS: list[Job] = [
    Job("integration.dispatch_outbox", timedelta(seconds=10), integration_jobs.dispatch_outbox),
    Job(
        "accounts.close_accounts_of_expired_policies",
        timedelta(hours=1),
        accounts_jobs.close_accounts_of_expired_policies,
    ),
]
