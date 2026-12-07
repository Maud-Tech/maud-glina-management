"""Só este módulo escreve nas posições diárias das contas das apólices."""

import uuid
from decimal import Decimal

from django.db import models
from django.db.models import Q


class ClosedPosition(models.Model):
    """Estoque diário de um lote de ativo, preservado por conta de custódia."""

    class PriceType(models.TextChoices):
        MKT = "MKT", "Mercado"
        MD = "MD", "Última cotação disponível"
        CURVE = "CURVE", "Curva"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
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
