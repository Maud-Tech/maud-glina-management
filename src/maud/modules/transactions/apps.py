from django.apps import AppConfig


class TransactionsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "maud.modules.transactions"
    label = "transactions"
    verbose_name = "Boletas"

    def ready(self) -> None:
        from maud.modules.accounts.api import register_policy_accounts_panel
        from maud.modules.products.api import register_capital_movement_readiness
        from maud.modules.transactions.capital_account_panel import capital_account_panel
        from maud.modules.transactions.readiness import capital_movement_readiness

        register_capital_movement_readiness(capital_movement_readiness)
        register_policy_accounts_panel(capital_account_panel)
