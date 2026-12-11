from django.apps import AppConfig


class TransactionsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "maud.modules.transactions"
    label = "transactions"
    verbose_name = "Boletas"
