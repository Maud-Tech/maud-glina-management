"""Importa agora o fechamento de câmbio (BCB PTAX) e índices (FRED) de um período.

    python manage.py import_market_prices                      # últimos MARKET_DATA_LOOKBACK_DAYS
    python manage.py import_market_prices --start 2026-01-01 --end 2026-12-18   # carga histórica

O Worker roda o mesmo caso de uso uma vez por dia. Só cria o que falta; nunca altera.
"""

from datetime import date, timedelta
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from maud.integration.jobs import import_market_prices_between
from maud.shared.clock import get_clock


class Command(BaseCommand):
    help = "Importa câmbio (BCB PTAX) e índices (FRED) do período. Repetir não duplica."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--start", type=date.fromisoformat, help="Primeiro dia (AAAA-MM-DD).")
        parser.add_argument("--end", type=date.fromisoformat, help="Último dia (AAAA-MM-DD).")

    def handle(self, *args: Any, **options: Any) -> None:
        end: date = options["end"] or get_clock().now().date()
        start: date = options["start"] or end - timedelta(days=settings.MARKET_DATA_LOOKBACK_DAYS)
        if start > end:
            raise CommandError("--start depois de --end.")
        report = import_market_prices_between(start, end)
        for line in report.differences:
            self.stdout.write(self.style.WARNING(f"diferente (mantido): {line}"))
        self.stdout.write(f"{start} a {end}: {report.summary()}")
        if report.failures:
            raise CommandError(f"Fontes com falha: {report.failures}")
