"""Substitui o único preço calculado de uma apólice e data."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from maud.modules.products.models import PolicyPrice


def execute(policy_id: UUID, reference_date: date, unit_price: Decimal) -> None:
    PolicyPrice.objects.filter(policy_id=policy_id, reference_date=reference_date).delete()
    PolicyPrice.objects.create(
        policy_id=policy_id,
        reference_date=reference_date,
        version=1,
        unit_price=unit_price,
        status=PolicyPrice.Status.PRELIMINARY,
    )
