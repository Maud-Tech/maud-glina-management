"""Consulta leve usada pela boleta de venda, sem expor lotes do fechamento."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from django.db.models import Sum

from maud.modules.accounts.api import policy_account_options
from maud.modules.positions.models import DailyClosing
from maud.shared.errors import DomainError


@dataclass(frozen=True)
class AvailablePositionQuery:
    policy_id: UUID
    account_id: UUID
    asset_id: UUID


@dataclass(frozen=True)
class AvailablePosition:
    quantity: Decimal
    position_date: date | None


def execute(query: AvailablePositionQuery) -> AvailablePosition:
    """Soma os lotes da conta no fechamento corrente da apólice."""
    account_ids = {item.id for item in policy_account_options(query.policy_id)}
    if query.account_id not in account_ids:
        raise DomainError("A conta não pertence à apólice.", code="account_wrong_policy")
    closing = (
        DailyClosing.objects.filter(policy_id=query.policy_id).order_by("-closing_date").first()
    )
    if closing is None:
        return AvailablePosition(Decimal("0"), None)
    quantity = closing.positions.filter(
        account_id=query.account_id, asset_id=query.asset_id
    ).aggregate(total=Sum("quantity"))["total"] or Decimal("0")
    return AvailablePosition(quantity, closing.closing_date)
