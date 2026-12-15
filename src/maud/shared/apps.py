from django.apps import AppConfig
from django.db.backends.signals import connection_created
from django.db.models.signals import post_migrate


class SharedConfig(AppConfig):
    name = "maud.shared"
    label = "shared"
    verbose_name = "Infraestrutura compartilhada"

    def ready(self) -> None:
        from maud.shared.cache import install_write_detector
        from maud.shared.db import apply_protections

        # A cada `migrate` (e no banco de teste): função e triggers dos ledgers.
        post_migrate.connect(apply_protections, sender=self, dispatch_uid="maud.shared.db")
        # Toda gravação no banco troca a geração do cache depois do commit (ADR 0017).
        connection_created.connect(install_write_detector, dispatch_uid="maud.shared.cache")
