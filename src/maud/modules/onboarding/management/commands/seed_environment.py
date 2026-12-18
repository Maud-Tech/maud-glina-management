"""Cadastro básico de um ambiente a partir de um arquivo JSON (`onboarding.seed_environment`).

    python manage.py seed_environment --file local-test/seed.json --actor <usuário>
    python manage.py seed_environment --file local-test/seed.json --actor <usuário> --apply

Sem `--apply`, só mostra o que faria. Só cria o que falta; nunca altera nem apaga.
"""

import json
from pathlib import Path
from typing import Any

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser
from pydantic import ValidationError as PydanticValidationError

from maud.modules.onboarding.features.seed_environment.handler import (
    SeedEnvironmentCommand,
    execute,
)
from maud.modules.onboarding.features.seed_environment.schemas import SeedFile
from maud.shared.errors import DomainError


class Command(BaseCommand):
    help = (
        "Cadastro básico do ambiente (moedas, países, empresas, produtos). Sem --apply, só mostra."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--file", required=True, help="Arquivo JSON com o cadastro.")
        parser.add_argument("--actor", required=True, help="Usuário que fica no histórico.")
        parser.add_argument("--apply", action="store_true", help="Grava de fato.")

    def handle(self, *args: Any, **options: Any) -> None:
        user = get_user_model().objects.filter(username=options["actor"], is_active=True).first()
        if user is None:
            raise CommandError(f"Usuário {options['actor']!r} não existe ou está inativo.")
        try:
            content = Path(options["file"]).read_text(encoding="utf-8")
            seed = SeedFile.model_validate(json.loads(content))
        except (OSError, json.JSONDecodeError, PydanticValidationError) as error:
            raise CommandError(f"Arquivo inválido: {error}") from None
        try:
            report = execute(
                SeedEnvironmentCommand(actor_id=user.pk, seed=seed, apply=options["apply"])
            )
        except (DomainError, ValidationError) as error:
            message = getattr(error, "message", None) or "; ".join(getattr(error, "messages", []))
            raise CommandError(f"Nada foi gravado. {message or error}") from None
        for line in report.lines:
            self.stdout.write(line)
        if report.applied:
            self.stdout.write(self.style.SUCCESS("Gravado."))
        else:
            self.stdout.write(self.style.WARNING("Simulação: nada foi gravado. Use --apply."))
