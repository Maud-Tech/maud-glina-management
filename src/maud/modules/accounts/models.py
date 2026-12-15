"""Só este módulo escreve nas tabelas de contas, tabelas de custo e histórico delas.

Apólice (products), prestador (providers) e moeda (entities) vêm de outros módulos, por string,
sem importar o model. Os status e escolhas têm a mesma fonte que as regras puras: `domain/`.
"""

import uuid
from typing import Any

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.db.models import Q

from maud.modules.accounts.domain.account import (
    AccountStatus,
    AccountType,
    AssetIdentifier,
    Executor,
    OrderChannel,
    StatementFrequency,
    StatementSource,
)
from maud.modules.accounts.domain.fees import (
    DEFAULT_DAY_COUNT,
    AccrualFrequency,
    CalculationBase,
    Period,
    RateConvention,
)
from maud.shared.db import append_only


def _choices(enum: type, labels: dict[str, str]) -> list[tuple[str, str]]:
    return [(member.value, labels[member.value]) for member in enum]  # type: ignore[attr-defined]


class PolicyAccount(models.Model):
    """Conta da apólice, onde ficam os ativos. Uma apólice tem várias."""

    class Status(models.TextChoices):
        DRAFT = AccountStatus.DRAFT.value, "Rascunho"
        ACTIVE = AccountStatus.ACTIVE.value, "Ativa"
        INACTIVE = AccountStatus.INACTIVE.value, "Inativa"
        CLOSED = AccountStatus.CLOSED.value, "Encerrada"

    TYPES = _choices(AccountType, {"CUSTODY": "Custódia de títulos", "CASH": "Caixa"})
    EXECUTORS = _choices(Executor, {"CUSTODIAN": "Custodiante", "BROKER": "Corretora"})
    CHANNELS = _choices(
        OrderChannel, {"SWIFT": "SWIFT", "PORTAL": "Portal", "EMAIL": "E-mail", "API": "API"}
    )
    SOURCES = _choices(
        StatementSource,
        {
            "SWIFT_MT535": "SWIFT MT535 (posição)",
            "SWIFT_MT940": "SWIFT MT940 (caixa)",
            "FILE": "Arquivo",
            "API": "API",
            "MANUAL": "Manual",
        },
    )
    FREQUENCIES = _choices(
        StatementFrequency, {"DAILY": "Diário", "WEEKLY": "Semanal", "MONTHLY": "Mensal"}
    )
    IDENTIFIERS = _choices(AssetIdentifier, {"ISIN": "ISIN", "CUSIP": "CUSIP", "TICKER": "Ticker"})

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.ForeignKey("products.Policy", on_delete=models.PROTECT, related_name="accounts")
    account_type = models.CharField(max_length=20, choices=TYPES)
    external_id = models.CharField(max_length=100)
    custodian = models.ForeignKey(
        "providers.ServiceProvider", on_delete=models.PROTECT, related_name="custodied_accounts"
    )
    broker = models.ForeignKey(
        "providers.ServiceProvider",
        on_delete=models.PROTECT,
        related_name="brokered_accounts",
        null=True,
        blank=True,
    )
    currency = models.ForeignKey(
        "entities.Currency", on_delete=models.PROTECT, related_name="policy_accounts"
    )
    executed_by = models.CharField(max_length=20, choices=EXECUTORS)
    order_channel = models.CharField(max_length=20, choices=CHANNELS)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    statement_source = models.CharField(max_length=20, choices=SOURCES)
    statement_frequency = models.CharField(max_length=20, choices=FREQUENCIES)
    asset_identifier = models.CharField(max_length=20, choices=IDENTIFIERS)
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["custodian", "external_id"], name="uq_account_external_id_per_custodian"
            ),
            models.CheckConstraint(
                condition=~Q(executed_by=Executor.BROKER.value) | Q(broker__isnull=False),
                name="ck_account_broker_when_broker_executes",
            ),
        ]

    def __str__(self) -> str:
        return self.external_id

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        # Compatibilidade temporária com cargas antigas durante a remoção das colunas.
        kwargs.pop("effective_from", None)
        kwargs.pop("effective_until", None)
        kwargs.pop("cash_account_id", None)
        super().__init__(*args, **kwargs)


class CostPaymentAccount(models.Model):
    """Conta padrão usada para pagar custos de uma apólice em determinada moeda."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.ForeignKey(
        "products.Policy", on_delete=models.PROTECT, related_name="cost_payment_accounts"
    )
    currency = models.ForeignKey(
        "entities.Currency", on_delete=models.PROTECT, related_name="cost_payment_accounts"
    )
    account = models.ForeignKey(
        PolicyAccount, on_delete=models.PROTECT, related_name="cost_payment_defaults"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["policy", "currency"], name="uq_cost_payment_account_policy_currency"
            )
        ]

    def __str__(self) -> str:
        return f"{self.policy_id}:{self.currency_id}:{self.account_id}"


@append_only
class FeeSchedule(models.Model):
    """Tabela de custo de um prestador, em versões. Só INSERT.

    Dona: a apólice (seguradora ou prestador vinculado a ela) ou a conta (custodiante, corretora
    ou prestador vinculado a ela). Cada prestador tem a própria sequência de versões na dona.
    """

    PERIODS = _choices(Period, {"MONTHLY": "Mensal", "QUARTERLY": "Trimestral", "ANNUAL": "Anual"})
    CONVENTIONS = _choices(
        RateConvention, {"LINEAR": "Linear (juro simples)", "EXPONENTIAL": "Exponencial (composto)"}
    )
    BASES = _choices(
        CalculationBase,
        {
            "MARKET_VALUE": "Valor de mercado",
            "NET_ASSETS": "PL",
            "PERIOD_AVERAGE": "Média do período",
        },
    )
    ACCRUALS = _choices(AccrualFrequency, {"DAILY": "Diária", "MONTHLY": "Mensal"})

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.ForeignKey(
        "products.Policy",
        on_delete=models.PROTECT,
        related_name="fee_schedules",
        null=True,
        blank=True,
    )
    account = models.ForeignKey(
        PolicyAccount,
        on_delete=models.PROTECT,
        related_name="fee_schedules",
        null=True,
        blank=True,
    )
    provider = models.ForeignKey(
        "providers.ServiceProvider", on_delete=models.PROTECT, related_name="fee_schedules"
    )
    version = models.PositiveIntegerField()
    effective_from = models.DateField()
    currency = models.ForeignKey(
        "entities.Currency", on_delete=models.PROTECT, related_name="fee_schedules"
    )
    minimum_amount = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    fixed_amount = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    fixed_period = models.CharField(max_length=20, choices=PERIODS)
    variable_rate_pct = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    rate_convention = models.CharField(max_length=20, choices=CONVENTIONS)
    day_count_basis = models.PositiveSmallIntegerField(default=DEFAULT_DAY_COUNT)
    calculation_base = models.CharField(max_length=20, choices=BASES)
    accrual_frequency = models.CharField(max_length=20, choices=ACCRUALS)
    billing_frequency = models.CharField(max_length=20, choices=PERIODS)
    prorate_partial_periods = models.BooleanField(default=True)
    accrual_day_of_month = models.PositiveSmallIntegerField(null=True, blank=True)
    reason = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(policy__isnull=False, account__isnull=True)
                | Q(policy__isnull=True, account__isnull=False),
                name="ck_fee_schedule_one_owner",
            ),
            models.UniqueConstraint(
                fields=["policy", "provider", "version"],
                condition=Q(policy__isnull=False),
                name="uq_fee_schedule_policy_provider_version",
            ),
            models.UniqueConstraint(
                fields=["account", "provider", "version"],
                condition=Q(account__isnull=False),
                name="uq_fee_schedule_account_provider_version",
            ),
            models.CheckConstraint(
                condition=(
                    Q(accrual_frequency=AccrualFrequency.MONTHLY.value)
                    & Q(accrual_day_of_month__gte=1, accrual_day_of_month__lte=31)
                )
                | (
                    ~Q(accrual_frequency=AccrualFrequency.MONTHLY.value)
                    & Q(accrual_day_of_month__isnull=True)
                ),
                name="ck_fee_schedule_accrual_day",
            ),
            models.CheckConstraint(
                condition=Q(day_count_basis__in=[252, 360, 365]),
                name="ck_fee_schedule_day_count",
            ),
        ]

    def __str__(self) -> str:
        return f"v{self.version} {self.effective_from}"


class PolicyProvider(models.Model):
    """Prestador vinculado à apólice num papel (securitizadora, gestora de recursos,
    estruturadora, administradora), ADR 0014. Na tela e na API: "vínculo" (`/service-links`).

    Seguradora, custodiante e corretora já vêm da apólice e da conta; o vínculo é para os demais.
    A conta não recebe vínculo.
    Desvincular encerra o vínculo com a data de saída (`exit_date`, a partir dela o custo dele não
    vale mais) e o instante do registro (`ended_at`); o histórico fica em AccountChange.
    Seguradora e custodiante da apólice e da conta não são vínculos: não saem por aqui.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.ForeignKey(
        "products.Policy", on_delete=models.PROTECT, related_name="policy_providers"
    )
    provider = models.ForeignKey(
        "providers.ServiceProvider", on_delete=models.PROTECT, related_name="policy_providers"
    )
    role = models.CharField(max_length=20)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)  # quando o desvínculo foi registrado
    exit_date = models.DateField(null=True, blank=True)  # data de saída do prestador

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["policy", "provider", "role"],
                condition=Q(ended_at__isnull=True),
                name="uq_policy_provider_open",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider_id} {self.role}"


@append_only
class AccountChange(models.Model):
    """Histórico das contas e das tabelas de custo de uma apólice. Só INSERT.

    `changed_by` vazio = feito pelo sistema (ex.: conta encerrada porque a apólice expirou).
    """

    class ObjectType(models.TextChoices):
        ACCOUNT = "ACCOUNT", "Conta"
        FEE_SCHEDULE = "FEE_SCHEDULE", "Tabela de custo"
        SERVICE_LINK = "SERVICE_LINK", "Prestador vinculado"
        COST_PAYMENT_ACCOUNT = "COST_PAYMENT_ACCOUNT", "Conta pagadora de custos"

    class Action(models.TextChoices):
        CREATED = "CREATED", "Criado"
        UPDATED = "UPDATED", "Alterado"
        STATUS_CHANGED = "STATUS_CHANGED", "Status alterado"
        ENDED = "ENDED", "Encerrado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.ForeignKey(
        "products.Policy", on_delete=models.PROTECT, related_name="account_changes"
    )
    account = models.ForeignKey(
        PolicyAccount, on_delete=models.PROTECT, related_name="changes", null=True, blank=True
    )
    object_type = models.CharField(max_length=20, choices=ObjectType.choices)
    object_id = models.UUIDField()
    action = models.CharField(max_length=20, choices=Action.choices)
    changes = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    reason = models.TextField(blank=True, default="")
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
    )
    changed_at = models.DateTimeField()

    class Meta:
        indexes = [models.Index(fields=["policy", "changed_at"], name="ix_account_change_time")]

    def __str__(self) -> str:
        return f"{self.object_type} {self.action}"
