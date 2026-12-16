"""Um dia do roteiro de teste de processamento (`onboarding.run_scenario_day`).

    python manage.py scenario_day --file /dev/stdin status
    python manage.py scenario_day --file /dev/stdin --actor <usuário> open
    python manage.py scenario_day --file /dev/stdin --actor <usuário> close --date 2026-11-03

`close` espera até `--wait` segundos os aportes e resgates do dia chegarem do passivo.
Quem chama dia a dia é o `local-test/run-scenario.sh`.
"""

import json
import time
from datetime import date
from pathlib import Path
from typing import Any

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser
from pydantic import ValidationError as PydanticValidationError

from maud.modules.onboarding.features.run_scenario_day.handler import (
    close_day,
    current_day,
    open_first_day,
)
from maud.modules.onboarding.features.run_scenario_day.schemas import ScenarioFile
from maud.shared.errors import DomainError


class Command(BaseCommand):
    help = "Roteiro de teste de processamento: status, open ou close de um dia."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("action", choices=("status", "open", "close"))
        parser.add_argument("--file", required=True, help="Roteiro JSON.")
        parser.add_argument("--actor", help="Usuário que fica no histórico (open e close).")
        parser.add_argument("--date", type=date.fromisoformat, help="Dia a fechar (close).")
        parser.add_argument("--wait", type=int, default=120, help="Segundos de espera do passivo.")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            scenario = ScenarioFile.model_validate(json.loads(Path(options["file"]).read_text()))
        except (OSError, json.JSONDecodeError, PydanticValidationError) as error:
            raise CommandError(f"Roteiro inválido: {error}") from None
        try:
            if options["action"] == "status":
                day = current_day(scenario)
                self.stdout.write(f"{day.processing_date or '-'} {day.status}")
                return
            actor = self._actor(options["actor"])
            if options["action"] == "open":
                day = open_first_day(actor, scenario)
                self.stdout.write(f"{day.processing_date} {day.status}")
                return
            if options["date"] is None:
                raise CommandError("close precisa de --date.")
            self._close(actor, scenario, options["date"], options["wait"])
        except (DomainError, ValidationError) as error:
            message = getattr(error, "message", None) or "; ".join(getattr(error, "messages", []))
            raise CommandError(message or str(error)) from None

    def _actor(self, username: str | None) -> int:
        user = get_user_model().objects.filter(username=username, is_active=True).first()
        if user is None:
            raise CommandError(f"Usuário {username!r} não existe ou está inativo.")
        return int(user.pk)

    def _close(self, actor: int, scenario: ScenarioFile, on: date, wait: int) -> None:
        deadline = time.monotonic() + wait
        while True:
            try:
                done = close_day(actor, scenario, on)
                break
            except DomainError as error:
                if error.code != "scenario_capital_missing" or time.monotonic() >= deadline:
                    raise
                time.sleep(2)
        closing = done.closing
        self.stdout.write(
            f"{on} fechado: PL {closing.net_asset_value:.2f} | cotas {closing.share_quantity:.8f}"
            f" | cota {closing.unit_price:.8f} | aportes/resgates {done.capital_movements}"
            f" | boletas novas {done.created_trades}"
            + (f" | avisos: {len(closing.warnings)}" if closing.warnings else "")
        )
