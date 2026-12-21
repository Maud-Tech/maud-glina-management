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


def market_prices_period(today: date) -> tuple[date, date]:
    """De N dias úteis atrás (MARKET_DATA_LOOKBACK_BUSINESS_DAYS, seg a sex) até hoje.

    Com 5, a rodada revê a última semana útil inteira: tapa o buraco de um dia sem rodada, de
    feriado ou de publicação atrasada. Só preenche o que falta; nunca substitui preço gravado.
    """
    start = today
    remaining = settings.MARKET_DATA_LOOKBACK_BUSINESS_DAYS
    while remaining > 0:
        start -= timedelta(days=1)
        if start.weekday() < 5:
            remaining -= 1
    return start, today


def import_market_prices() -> None:
    """Job diário (6h): fechamento da última semana útil, preenchendo só os dias que faltam."""
    if not settings.MARKET_DATA_ENABLED:
        log.debug("MARKET_DATA_ENABLED desligado: cotações não importadas")
        return
    start, end = market_prices_period(get_clock().now().date())
    report = import_market_prices_between(start, end)
    log.info("cotações %s a %s: %s", start, end, report.summary())
    for line in report.differences:
        log.warning("cotação diferente da gravada (mantida): %s", line)
