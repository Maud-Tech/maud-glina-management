"""Substitui o único preço calculado de uma apólice e data."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from maud.modules.products.models import PolicyPrice

INITIAL_POLICY_UNIT_PRICE = Decimal("100.000000000000")


def execute(
    policy_id: UUID,
    reference_date: date,
    unit_price: Decimal,
    *,
    status: str = PolicyPrice.Status.FINAL,
) -> None:
    PolicyPrice.objects.filter(policy_id=policy_id, reference_date=reference_date).delete()
    PolicyPrice.objects.create(
        policy_id=policy_id,
        reference_date=reference_date,
        version=1,
        unit_price=unit_price,
        status=status,
    )


def open_preliminary(policy_id: UUID, reference_date: date) -> None:
    """Abre o dia com a última cota conhecida, explicitamente provisória."""
    previous = (
        PolicyPrice.objects.filter(
            policy_id=policy_id,
            reference_date__lt=reference_date,
            status=PolicyPrice.Status.FINAL,
        )
        .order_by("-reference_date", "-version")
        .first()
    )
    unit_price = previous.unit_price if previous is not None else INITIAL_POLICY_UNIT_PRICE
    execute(
        policy_id,
        reference_date,
        unit_price,
        status=PolicyPrice.Status.PRELIMINARY,
    )


def delete_from(policy_id: UUID, reference_date: date) -> None:
    PolicyPrice.objects.filter(policy_id=policy_id, reference_date__gte=reference_date).delete()
