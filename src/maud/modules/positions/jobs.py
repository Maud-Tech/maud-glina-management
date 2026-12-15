"""Jobs do processamento econômico, agendados em maud/jobs/schedule.py."""

import logging

from maud.modules.positions.features.process_daily_range.handler import execute_next_queued

log = logging.getLogger(__name__)


def process_queued_runs() -> None:
    run = execute_next_queued()
    if run is not None:
        log.info("processamento %s terminou com status %s", run.id, run.status)
