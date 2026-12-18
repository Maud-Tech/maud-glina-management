"""Jobs do módulo integration. Quando cada um roda está em maud/jobs/schedule.py."""

import logging
from datetime import date, timedelta

from django.conf import settings

from maud.integration.adapters.bcb.client import BcbPtaxClient
from maud.integration.adapters.fred.client import FredClient
from maud.integration.adapters.webhook.client import WebhookClient
from maud.integration.features.dispatch_outbox.handler import execute as dispatch
from maud.integration.features.import_market_prices.handler import ImportReport
from maud.integration.features.import_market_prices.handler import execute as import_prices
from maud.shared.clock import get_clock

log = logging.getLogger(__name__)


def dispatch_outbox() -> None:
    """Entrega ao parceiro os avisos pendentes do outbox."""
    if not settings.WEBHOOK_URL:
        log.debug("WEBHOOK_URL não configurada: avisos ficam na fila")
        return

    webhook = WebhookClient(url=settings.WEBHOOK_URL, secret=settings.WEBHOOK_SECRET)
    result = dispatch(webhook)

    if result.sent or result.failed:
        log.info("outbox: %d enviados, %d falharam", result.sent, result.failed)


def import_market_prices_between(start: date, end: date) -> ImportReport:
    """Câmbio (BCB PTAX) e índices (FRED) do período; repetir não duplica. Usado pelo comando."""
    timeout = settings.MARKET_DATA_TIMEOUT_SECONDS
    return import_prices(BcbPtaxClient(timeout), FredClient(timeout), start, end)


def import_market_prices() -> None:
    """Job diário: fechamento dos últimos MARKET_DATA_LOOKBACK_DAYS dias."""
    if not settings.MARKET_DATA_ENABLED:
        log.debug("MARKET_DATA_ENABLED desligado: cotações não importadas")
        return
    today = get_clock().now().date()
    report = import_market_prices_between(
        today - timedelta(days=settings.MARKET_DATA_LOOKBACK_DAYS), today
    )
    log.info("cotações: %s", report.summary())
    for line in report.differences:
        log.warning("cotação diferente da gravada (mantida): %s", line)
