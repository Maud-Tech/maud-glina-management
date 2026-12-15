"""Invalida todo o cache (troca a geração). Rode depois de SQL direto no banco; o deploy já roda.

python manage.py clear_cache
"""

from typing import Any

from django.core.management.base import BaseCommand

from maud.shared.cache import bump_generation


class Command(BaseCommand):
    help = "Invalida todo o cache (troca a geração)."

    def handle(self, *args: Any, **options: Any) -> None:
        if bump_generation():
            self.stdout.write("Cache invalidado.")
        else:
            # Não falha o deploy: sem Redis, ninguém lê do cache, e ele troca a geração ao voltar.
            self.stderr.write("Redis indisponível ou não configurado; nada a invalidar agora.")
