from datetime import date
from decimal import Decimal
from uuid import UUID

from maud.modules.accounts.api import policy_account_ids
from maud.modules.assets.api import asset_views
from maud.modules.products.api import policy_view
from maud.modules.transactions.domain.ticket import LegData, TicketData, validate_ticket
from maud.modules.transactions.models import PolicyProcessingState
from maud.shared.errors import DomainError, NotFoundError


def validate_for_policy(policy_id: UUID, data: TicketData) -> None:
    if policy_view(policy_id) is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")
    state = PolicyProcessingState.objects.filter(policy_id=policy_id).first()
    if state is None:
        raise DomainError("Abra o processamento da apólice.", code="processing_not_open")
    assets = asset_views({leg.asset_id for leg in data.legs})
    validate_ticket(
        data,
        processing_date=state.processing_date,
        processing_status=state.status,
        policy_account_ids=frozenset(policy_account_ids(policy_id)),
        asset_families={asset_id: asset.family for asset_id, asset in assets.items()},
        open_ended_fund_ids=frozenset(
            asset_id for asset_id, asset in assets.items() if asset.is_open_ended_fund
        ),
    )


def ticket_data(
    *,
    transaction_type: str,
    operation_date: date,
    quotation_date: date | None,
    settlement_date: date,
    policy_share_quantity: Decimal | None,
    legs: tuple[LegData, ...],
) -> TicketData:
    return TicketData(
        transaction_type=transaction_type,
        operation_date=operation_date,
        quotation_date=quotation_date,
        settlement_date=settlement_date,
        policy_share_quantity=policy_share_quantity,
        legs=legs,
    )
