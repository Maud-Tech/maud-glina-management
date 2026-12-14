"""Só este módulo escreve nas boletas e no estado corrente de processamento."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from maud.modules.transactions.domain.ticket import (
    ProcessingStatus,
    QuantityOrigin,
    TransactionType,
)


class PolicyProcessingState(models.Model):
    """Uma única linha por apólice com o dia corrente aberto ou fechado."""

    STATUS_CHOICES = [
        (item.value, "Aberto" if item == ProcessingStatus.OPEN else "Fechado")
        for item in ProcessingStatus
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.OneToOneField(
        "products.Policy", on_delete=models.PROTECT, related_name="processing_state"
    )
    processing_date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.policy_id}:{self.processing_date}:{self.status}"


class CapitalMovementAccount(models.Model):
    """Conta padrão de caixa usada em aportes e resgates de uma apólice e moeda."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.ForeignKey(
        "products.Policy", on_delete=models.PROTECT, related_name="capital_movement_accounts"
    )
    currency = models.ForeignKey(
        "entities.Currency", on_delete=models.PROTECT, related_name="capital_movement_accounts"
    )
    account = models.ForeignKey(
        "accounts.PolicyAccount",
        on_delete=models.PROTECT,
        related_name="capital_movement_defaults",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["policy", "currency"], name="uq_capital_account_policy_currency"
            )
        ]

    def __str__(self) -> str:
        return f"{self.policy_id}:{self.currency_id}:{self.account_id}"


class CapitalMovementInbox(models.Model):
    """Liquidação recebida do Shareholder, preservada até virar boleta."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pendente"
        BOOKED = "BOOKED", "Boletada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    operation_id = models.UUIDField(unique=True)
    product_code = models.CharField(max_length=12)
    operation_type = models.CharField(max_length=20)
    paid_amount = models.DecimalField(max_digits=20, decimal_places=2)
    currency = models.CharField(max_length=3)
    paid_at = models.DateTimeField()
    payment_reference = models.CharField(max_length=200, blank=True, default="")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    pending_reason = models.CharField(max_length=500, blank=True, default="")
    ticket = models.OneToOneField(
        "transactions.TransactionTicket",
        on_delete=models.PROTECT,
        related_name="capital_movement_source",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(operation_type__in=["CONTRIBUTION", "REDEMPTION"]),
                name="ck_capital_inbox_type_valid",
            ),
            models.CheckConstraint(
                condition=Q(paid_amount__gt=0), name="ck_capital_inbox_amount_positive"
            ),
            models.CheckConstraint(
                condition=Q(status__in=["PENDING", "BOOKED"]),
                name="ck_capital_inbox_status_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.operation_id}:{self.status}"


class TransactionTicket(models.Model):
    """Movimento editável enquanto sua data ainda estiver aberta para processamento."""

    TYPE_CHOICES = [(item.value, item.value.title()) for item in TransactionType]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.ForeignKey(
        "products.Policy", on_delete=models.PROTECT, related_name="transaction_tickets"
    )
    transaction_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    operation_date = models.DateField()
    quotation_date = models.DateField(null=True, blank=True)
    settlement_date = models.DateField()
    policy_share_quantity = models.DecimalField(
        max_digits=28, decimal_places=8, null=True, blank=True
    )
    observation = models.TextField(blank=True, default="")
    source_provider = models.CharField(max_length=100, blank=True, default="")
    source_locator = models.CharField(max_length=200, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(settlement_date__gte=models.F("operation_date")),
                name="ck_ticket_settlement_after_operation",
            ),
            models.CheckConstraint(
                condition=Q(policy_share_quantity__isnull=True) | Q(policy_share_quantity__gt=0),
                name="ck_ticket_policy_shares_positive",
            ),
            models.UniqueConstraint(
                fields=["source_provider", "source_locator"],
                condition=~Q(source_provider="") & ~Q(source_locator=""),
                name="uq_ticket_source_locator",
            ),
        ]
        indexes = [
            models.Index(fields=["policy", "operation_date"], name="ix_ticket_policy_date"),
            models.Index(fields=["transaction_type", "operation_date"], name="ix_ticket_type_date"),
        ]

    def __str__(self) -> str:
        return f"{self.transaction_type}:{self.operation_date}:{self.id}"


class TransactionLeg(models.Model):
    """Efeito assinado da boleta sobre um ativo numa conta da apólice."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ticket = models.ForeignKey(TransactionTicket, on_delete=models.CASCADE, related_name="legs")
    account = models.ForeignKey(
        "accounts.PolicyAccount", on_delete=models.PROTECT, related_name="transaction_legs"
    )
    asset = models.ForeignKey(
        "assets.Asset", on_delete=models.PROTECT, related_name="transaction_legs"
    )
    quantity = models.DecimalField(max_digits=30, decimal_places=12, null=True, blank=True)
    quantity_origin = models.CharField(
        max_length=20,
        choices=[(item.value, item.value.title()) for item in QuantityOrigin],
        default=QuantityOrigin.INFORMED,
    )
    unit_price = models.DecimalField(max_digits=30, decimal_places=12, null=True, blank=True)
    financial_amount = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__isnull=True) | Q(quantity__gt=0) | Q(quantity__lt=0),
                name="ck_ticket_leg_quantity_nonzero",
            ),
            models.CheckConstraint(
                condition=Q(quantity_origin__in=[item.value for item in QuantityOrigin]),
                name="ck_ticket_leg_quantity_origin_valid",
            ),
            models.CheckConstraint(
                condition=Q(unit_price__isnull=True) | Q(unit_price__gt=0),
                name="ck_ticket_leg_price_positive",
            ),
            models.CheckConstraint(
                condition=Q(financial_amount__isnull=True) | Q(financial_amount__gt=0),
                name="ck_ticket_leg_financial_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.ticket_id}:{self.asset_id}:{self.quantity}"
