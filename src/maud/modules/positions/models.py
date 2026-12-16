"""Só este módulo escreve nas posições diárias das contas das apólices."""

import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q


class ProcessingRun(models.Model):
    """Execução de um período; cada dia confirma ou desfaz de forma independente."""

    class Mode(models.TextChoices):
        NORMAL = "NORMAL", "Processamento"
        REPROCESS = "REPROCESS", "Reprocessamento"

    class Status(models.TextChoices):
        QUEUED = "QUEUED", "Aguardando"
        RUNNING = "RUNNING", "Em andamento"
        COMPLETED = "COMPLETED", "Concluída"
        FAILED = "FAILED", "Interrompida"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.ForeignKey(
        "products.Policy", on_delete=models.PROTECT, related_name="processing_runs"
    )
    mode = models.CharField(max_length=20, choices=Mode.choices)
    start_date = models.DateField()
    target_date = models.DateField()
    last_completed_date = models.DateField(null=True, blank=True)
    failed_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RUNNING)
    reason = models.CharField(max_length=500, blank=True, default="")
    error_code = models.CharField(max_length=100, blank=True, default="")
    error_message = models.CharField(max_length=1000, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.policy_id}:{self.start_date}:{self.target_date}"


class DailyClosing(models.Model):
    """Único resultado econômico corrente de uma apólice em um dia."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.ForeignKey(
        "products.Policy", on_delete=models.PROTECT, related_name="daily_closings"
    )
    run = models.ForeignKey(ProcessingRun, on_delete=models.PROTECT, related_name="closings")
    closing_date = models.DateField()
    status = models.CharField(max_length=20, default="PRELIMINARY")
    net_asset_value = models.DecimalField(max_digits=30, decimal_places=12)
    share_quantity = models.DecimalField(max_digits=30, decimal_places=12)
    unit_price = models.DecimalField(max_digits=30, decimal_places=12)
    warnings = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["policy", "closing_date"], name="uq_daily_closing_policy_date"
            ),
            models.CheckConstraint(
                condition=Q(net_asset_value__gte=0), name="ck_daily_closing_nav_nonnegative"
            ),
            models.CheckConstraint(
                condition=Q(share_quantity__gt=0), name="ck_daily_closing_shares_positive"
            ),
            models.CheckConstraint(
                condition=Q(unit_price__gt=0), name="ck_daily_closing_price_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.policy_id}:{self.closing_date}"


class DailyCostAccrual(models.Model):
    """Memória do custo reconhecido em um dia de processamento."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.ForeignKey(
        "products.Policy", on_delete=models.PROTECT, related_name="daily_cost_accruals"
    )
    run = models.ForeignKey(ProcessingRun, on_delete=models.PROTECT, related_name="cost_accruals")
    fee_schedule = models.ForeignKey(
        "accounts.FeeSchedule", on_delete=models.PROTECT, related_name="daily_accruals"
    )
    provider = models.ForeignKey(
        "providers.ServiceProvider", on_delete=models.PROTECT, related_name="daily_cost_accruals"
    )
    account = models.ForeignKey(
        "accounts.PolicyAccount",
        on_delete=models.PROTECT,
        related_name="daily_cost_accruals",
        null=True,
        blank=True,
    )
    reference_date = models.DateField()
    currency = models.CharField(max_length=3)
    calculation_base = models.DecimalField(max_digits=30, decimal_places=12)
    annual_rate_pct = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    daily_factor = models.DecimalField(max_digits=30, decimal_places=18)
    variable_amount = models.DecimalField(max_digits=30, decimal_places=12)
    minimum_amount = models.DecimalField(max_digits=30, decimal_places=12)
    fixed_amount = models.DecimalField(max_digits=30, decimal_places=12)
    adjustment_amount = models.DecimalField(max_digits=30, decimal_places=12, default=Decimal("0"))
    prorate_partial_periods = models.BooleanField(default=True)
    accrued_amount = models.DecimalField(max_digits=30, decimal_places=12)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["policy", "reference_date", "fee_schedule"],
                name="uq_daily_cost_policy_date_schedule",
            ),
            models.CheckConstraint(
                condition=Q(calculation_base__gte=0), name="ck_daily_cost_base_nonnegative"
            ),
            models.CheckConstraint(
                condition=Q(accrued_amount__gte=0), name="ck_daily_cost_amount_nonnegative"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.policy_id}:{self.reference_date}:{self.provider_id}"


class CostPayable(models.Model):
    """Obrigação mensal consolidada e sua boleta interna de pagamento."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.ForeignKey(
        "products.Policy", on_delete=models.PROTECT, related_name="cost_payables"
    )
    provider = models.ForeignKey(
        "providers.ServiceProvider", on_delete=models.PROTECT, related_name="cost_payables"
    )
    account = models.ForeignKey(
        "accounts.PolicyAccount",
        on_delete=models.PROTECT,
        related_name="cost_payables",
        null=True,
        blank=True,
    )
    payment_account = models.ForeignKey(
        "accounts.PolicyAccount", on_delete=models.PROTECT, related_name="payable_costs"
    )
    currency = models.CharField(max_length=3)
    competence_start = models.DateField()
    competence_end = models.DateField()
    amount = models.DecimalField(max_digits=30, decimal_places=12)
    paid_amount = models.DecimalField(max_digits=30, decimal_places=12, default=Decimal("0"))
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_ticket = models.OneToOneField(
        "transactions.TransactionTicket",
        on_delete=models.PROTECT,
        related_name="cost_payment",
        null=True,
        blank=True,
    )
    payment_scheduled_for = models.DateField(null=True, blank=True)
    payment_created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["policy", "provider", "account", "currency", "competence_start"],
                name="uq_cost_payable_owner_competence",
                nulls_distinct=False,
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name="ck_cost_payable_positive"),
            models.CheckConstraint(
                condition=Q(paid_amount__gte=0) & Q(paid_amount__lte=models.F("amount")),
                name="ck_cost_payable_paid_valid",
            ),
            models.CheckConstraint(
                condition=Q(competence_end__gte=models.F("competence_start")),
                name="ck_cost_payable_period_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        payment_ticket__isnull=True,
                        payment_scheduled_for__isnull=True,
                        payment_created_by__isnull=True,
                    )
                    | Q(
                        payment_ticket__isnull=False,
                        payment_scheduled_for__isnull=False,
                        payment_created_by__isnull=False,
                    )
                ),
                name="ck_cost_payable_payment_schedule_complete",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.policy_id}:{self.competence_start}:{self.provider_id}"


class ClosedObligation(models.Model):
    """Direito ou obrigação financeira ainda pendente ao final do dia."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    closing = models.ForeignKey(DailyClosing, on_delete=models.CASCADE, related_name="obligations")
    ticket = models.ForeignKey(
        "transactions.TransactionTicket",
        on_delete=models.PROTECT,
        related_name="closed_obligations",
    )
    account = models.ForeignKey(
        "accounts.PolicyAccount", on_delete=models.PROTECT, related_name="closed_obligations"
    )
    currency = models.CharField(max_length=3)
    amount = models.DecimalField(max_digits=30, decimal_places=12)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["closing", "ticket"], name="uq_closed_obligation_closing_ticket"
            ),
            models.CheckConstraint(condition=~Q(amount=0), name="ck_closed_obligation_nonzero"),
        ]

    def __str__(self) -> str:
        return f"{self.closing_id}:{self.ticket_id}"


class ClosedAssetEventRight(models.Model):
    """Direito bruto de evento ainda aberto ao final de um fechamento."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    closing = models.ForeignKey(
        DailyClosing, on_delete=models.CASCADE, related_name="asset_event_rights"
    )
    event = models.ForeignKey(
        "assets.AssetEvent", on_delete=models.PROTECT, related_name="closed_rights"
    )
    economic_id = models.UUIDField()
    account = models.ForeignKey(
        "accounts.PolicyAccount", on_delete=models.PROTECT, related_name="asset_event_rights"
    )
    asset = models.ForeignKey(
        "assets.Asset", on_delete=models.PROTECT, related_name="asset_event_rights"
    )
    currency = models.CharField(max_length=3)
    recognition_date = models.DateField()
    expected_settlement_date = models.DateField(null=True, blank=True)
    effective_settlement_date = models.DateField(null=True, blank=True)
    eligible_quantity = models.DecimalField(max_digits=30, decimal_places=12)
    amount = models.DecimalField(max_digits=30, decimal_places=12)
    allocations = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["closing", "economic_id", "account"],
                name="uq_event_right_closing_economic_account",
            ),
            models.CheckConstraint(
                condition=Q(eligible_quantity__gt=0), name="ck_event_right_quantity_positive"
            ),
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="ck_event_right_amount_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.closing_id}:{self.economic_id}:{self.account_id}"


class AssetEventEffect(models.Model):
    """Reconhecimento ou liquidação derivada de evento dentro de um fechamento."""

    class Stage(models.TextChoices):
        RECOGNITION = "RECOGNITION", "Reconhecimento"
        SETTLEMENT = "SETTLEMENT", "Liquidação"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    closing = models.ForeignKey(
        DailyClosing, on_delete=models.CASCADE, related_name="asset_event_effects"
    )
    event = models.ForeignKey(
        "assets.AssetEvent", on_delete=models.PROTECT, related_name="processing_effects"
    )
    economic_id = models.UUIDField()
    account = models.ForeignKey(
        "accounts.PolicyAccount", on_delete=models.PROTECT, related_name="asset_event_effects"
    )
    asset = models.ForeignKey(
        "assets.Asset", on_delete=models.PROTECT, related_name="asset_event_effects"
    )
    stage = models.CharField(max_length=20, choices=Stage.choices)
    effect_date = models.DateField()
    currency = models.CharField(max_length=3)
    eligible_quantity = models.DecimalField(max_digits=30, decimal_places=12)
    amount = models.DecimalField(max_digits=30, decimal_places=12)
    allocations = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["closing", "economic_id", "account", "stage"],
                name="uq_event_effect_closing_economic_account_stage",
            ),
            models.CheckConstraint(
                condition=Q(eligible_quantity__gt=0), name="ck_event_effect_quantity_positive"
            ),
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="ck_event_effect_amount_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.closing_id}:{self.economic_id}:{self.stage}:{self.account_id}"


class ClosedPosition(models.Model):
    """Estoque diário de um lote de ativo, preservado por conta de custódia."""

    class PriceType(models.TextChoices):
        MKT = "MKT", "Mercado"
        MD = "MD", "Última cotação disponível"
        CURVE = "CURVE", "Curva"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    closing = models.ForeignKey(
        DailyClosing,
        on_delete=models.CASCADE,
        related_name="positions",
        null=True,
        blank=True,
    )
    account = models.ForeignKey(
        "accounts.PolicyAccount",
        on_delete=models.PROTECT,
        related_name="closed_positions",
    )
    asset = models.ForeignKey(
        "assets.Asset",
        on_delete=models.PROTECT,
        related_name="closed_positions",
    )
    position_date = models.DateField()
    open_date = models.DateField()
    adjusted_open_price = models.DecimalField(
        max_digits=30, decimal_places=12, null=True, blank=True
    )
    quantity = models.DecimalField(max_digits=30, decimal_places=12)
    open_price = models.DecimalField(max_digits=30, decimal_places=12, null=True, blank=True)
    current_price = models.DecimalField(max_digits=30, decimal_places=12, null=True, blank=True)
    price_type = models.CharField(
        max_length=20,
        choices=PriceType.choices,
        blank=True,
        default="",
    )
    price_reference_date = models.DateField(null=True, blank=True)
    observation = models.CharField(max_length=500, blank=True, default="")
    income_tax = models.DecimalField(max_digits=30, decimal_places=12, null=True, blank=True)
    position_factor = models.DecimalField(
        max_digits=30,
        decimal_places=12,
        default=Decimal("1"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["account", "position_date", "asset", "open_date", "open_price"],
                name="uq_position_account_date_asset_lot",
                nulls_distinct=False,
            ),
            models.CheckConstraint(
                condition=Q(position_factor__gt=0),
                name="ck_position_factor_positive",
            ),
            models.CheckConstraint(
                condition=Q(price_type="") | Q(price_type__in=["MKT", "MD", "CURVE"]),
                name="ck_position_price_type_valid",
            ),
        ]
        indexes = [
            models.Index(fields=["account", "position_date"], name="ix_position_account_date"),
            models.Index(fields=["asset", "position_date"], name="ix_position_asset_date"),
        ]

    def __str__(self) -> str:
        return f"{self.account_id}:{self.asset_id}:{self.position_date}"
