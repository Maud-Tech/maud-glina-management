"""Revoga a chave de um cliente da API (ADR 0013). O histórico continua apontando para ele.

uv run python manage.py revoke_api_client carga-inicial
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from maud.shared.api_clients import revoke
from maud.shared.errors import DomainError


class Command(BaseCommand):
    help = "Revoga a chave de um cliente da API."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("name")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            client = revoke(options["name"])
        except DomainError as error:
            raise CommandError(error.message) from error
        self.stdout.write(f"Chave do cliente {client.name} revogada.")
