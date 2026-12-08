"""Cria um cliente da API e mostra a chave UMA vez (ADR 0013).

    uv run python manage.py create_api_client carga-inicial --scope read --scope write

Guarde a chave num cofre e entregue por canal seguro: o banco só tem o hash dela.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from maud.shared.api_clients import issue_key
from maud.shared.errors import DomainError


class Command(BaseCommand):
    help = "Cria um cliente da API (escopos read/write) e mostra a chave uma única vez."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("name", help="nome do cliente: letras minúsculas, números e hífen")
        parser.add_argument(
            "--scope", action="append", default=[], help="read e/ou write (repita o argumento)"
        )

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            client, key = issue_key(options["name"], options["scope"] or ["read"])
        except DomainError as error:
            raise CommandError(error.message) from error
        self.stdout.write(f"Cliente {client.name} criado com escopos: {', '.join(client.scopes)}.")
        self.stdout.write("Chave (aparece só agora; guarde num cofre):")
        self.stdout.write(key)
