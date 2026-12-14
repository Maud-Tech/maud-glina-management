"""Persistir uma liquidação externa e boletá-la quando a apólice estiver pronta."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal, cast
from uuid import UUID

from django.db import transaction

from maud.modules.accounts.api import ACCOUNT_ACTIVE, policy_account_options
from maud.modules.assets.api import cash_asset_id
from maud.modules.products.api import policy_view_by_product_code
from maud.modules.transactions.domain.ticket import LegData, QuantityOrigin
from maud.modules.transactions.features.create_ticket.handler import CreateTicketCommand
from maud.modules.transactions.features.create_ticket.handler import execute as create_ticket
from maud.modules.transactions.features.receive_capital_movement.schemas import (
    CapitalMovementResponse,
)
from maud.modules.transactions.models import (
    CapitalMovementAccount,
    CapitalMovementInbox,
    PolicyProcessingState,
)
from maud.shared.errors import ConflictError, NotFoundError


@dataclass(frozen=True)
class ReceiveCapitalMovementCommand:
    actor_id: int
    operation_id: UUID
    product_code: str
    operation_type: str
    paid_amount: Decimal
    currency: str
    paid_at: datetime
    payment_reference: str = ""


def _response(item: CapitalMovementInbox) -> CapitalMovementResponse:
    return CapitalMovementResponse(
        operation_id=item.operation_id,
        status=cast(Literal["PENDING", "BOOKED"], item.status),
        ticket_id=item.ticket_id,
        pending_reason=item.pending_reason,
    )


def _pending(item: CapitalMovementInbox, reason: str) -> CapitalMovementResponse:
    item.status = CapitalMovementInbox.Status.PENDING
    item.pending_reason = reason
    item.save(update_fields=["status", "pending_reason", "updated_at"])
    return _response(item)


def execute(command: ReceiveCapitalMovementCommand) -> CapitalMovementResponse:
    policy = policy_view_by_product_code(command.product_code)
    if policy is None:
        raise NotFoundError(
            "Não existe apólice para o código do produto.", code="capital_policy_not_found"
        )

    with transaction.atomic():
        item, created = CapitalMovementInbox.objects.select_for_update().get_or_create(
            operation_id=command.operation_id,
            defaults={
                "product_code": command.product_code,
                "operation_type": command.operation_type,
                "paid_amount": command.paid_amount,
                "currency": command.currency,
                "paid_at": command.paid_at,
                "payment_reference": command.payment_reference,
            },
        )
        if not created:
            if (
                item.product_code != command.product_code
                or item.operation_type != command.operation_type
                or item.paid_amount != command.paid_amount
                or item.currency != command.currency
                or item.paid_at != command.paid_at
                or item.payment_reference != command.payment_reference
            ):
                raise ConflictError(
                    "A repetição da operação chegou com dados diferentes.",
                    code="capital_movement_payload_conflict",
                )
            if item.status == CapitalMovementInbox.Status.BOOKED:
                return _response(item)

        default = CapitalMovementAccount.objects.filter(
            policy_id=policy.id, currency_id=command.currency
        ).first()
        if default is None:
            return _pending(item, "Configure a conta padrão da apólice para esta moeda.")
        account = next(
            (row for row in policy_account_options(policy.id) if row.id == default.account_id),
            None,
        )
        if (
            account is None
            or account.currency != command.currency
            or account.status != ACCOUNT_ACTIVE
        ):
            return _pending(item, "A conta padrão precisa estar ativa e na moeda da liquidação.")
        asset_id = cash_asset_id(command.currency)
        if asset_id is None:
            return _pending(item, "Cadastre o ativo de caixa da moeda da liquidação.")

        settlement_date = command.paid_at.date()
        state = (
            PolicyProcessingState.objects.select_for_update().filter(policy_id=policy.id).first()
        )
        if state is None:
            state = PolicyProcessingState.objects.create(
                policy_id=policy.id,
                processing_date=settlement_date,
                status="OPEN",
                updated_by_id=command.actor_id,
            )
        elif state.processing_date > settlement_date or (
            state.processing_date == settlement_date and state.status == "CLOSED"
        ):
            return _pending(
                item, "A liquidação pertence a um dia já fechado e exige reprocessamento."
            )
        elif state.status == "CLOSED":
            state.processing_date += timedelta(days=1)
            state.status = "OPEN"
            state.updated_by_id = command.actor_id
            state.save(update_fields=["processing_date", "status", "updated_by", "updated_at"])

        sign = Decimal("1") if command.operation_type == "CONTRIBUTION" else Decimal("-1")
        ticket = create_ticket(
            CreateTicketCommand(
                actor_id=command.actor_id,
                policy_id=policy.id,
                transaction_type=command.operation_type,
                operation_date=settlement_date,
                quotation_date=None,
                settlement_date=settlement_date,
                policy_share_quantity=None,
                legs=(
                    LegData(
                        account_id=default.account_id,
                        asset_id=asset_id,
                        quantity=sign * command.paid_amount,
                        financial_amount=command.paid_amount,
                        quantity_origin=QuantityOrigin.INFORMED,
                    ),
                ),
                observation=f"Liquidação Shareholder {command.operation_id}",
                source_provider="shareholder",
                source_locator=str(command.operation_id),
            )
        )
        item.status = CapitalMovementInbox.Status.BOOKED
        item.ticket_id = ticket.id
        item.pending_reason = ""
        item.save(update_fields=["status", "ticket", "pending_reason", "updated_at"])
        return _response(item)
