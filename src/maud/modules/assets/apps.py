from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AssetsConfig(AppConfig):
    name = "maud.modules.assets"
    label = "assets"
    verbose_name = "Ativos"

    def ready(self) -> None:
        from maud.modules.assets.features.synchronize_currency_cash_assets.handler import (
            currency_saved,
            synchronize_after_migrate,
        )
        from maud.modules.entities.api import register_currency_saved_handler

        register_currency_saved_handler(currency_saved)
        post_migrate.connect(
            synchronize_after_migrate,
            sender=self,
            dispatch_uid="maud.assets.synchronize_currency_cash_assets",
        )
