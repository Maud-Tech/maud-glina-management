from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "maud.modules.accounts"
    label = "accounts"
    verbose_name = "Contas da apólice e custos"

    def ready(self) -> None:
        # O products pergunta "tem conta ativa e custo da seguradora?" sem importar este módulo
        from maud.modules.accounts.readiness import policy_readiness
        from maud.modules.products.api import register_policy_readiness

        register_policy_readiness(policy_readiness)
