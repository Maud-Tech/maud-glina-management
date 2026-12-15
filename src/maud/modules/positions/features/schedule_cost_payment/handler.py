"""Agenda uma única boleta interna para quitar uma obrigação mensal."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from django.db import transaction

from maud.modules.accounts.api import policy_account_options
from maud.modules.assets.api import cash_asset_id
from maud.modules.positions.domain.business_calendar import is_business_day
from maud.modules.positions.models import CostPayable
from maud.modules.providers.api import provider_names
from maud.modules.transactions.api import create_cost_payment_ticket, processing_state
from maud.shared.errors import DomainError, NotFoundError


@dataclass(frozen=True)
class ScheduleCostPaymentCommand:
    actor_id: int
    payable_id: UUID
    settlement_date: date


@transaction.atomic
def execute(command: ScheduleCostPaymentCommand) -> UUID:
    payable = CostPayable.objects.select_for_update().filter(pk=command.payable_id).first()
    if payable is None:
        raise NotFoundError("Obrigação de custo não encontrada.", code="cost_payable_not_found")
    if payable.paid_amount > 0 or payable.paid_at is not None:
        raise DomainError("A obrigação já foi paga.", code="cost_payable_already_paid")
    if payable.payment_ticket_id is not None:
        raise DomainError(
            "A obrigação já possui pagamento agendado.", code="cost_payment_already_scheduled"
        )
    if command.settlement_date < payable.competence_end:
        raise DomainError(
            "O pagamento não pode anteceder o fim da competência.",
            code="cost_payment_before_payable",
        )
    state = processing_state(payable.policy_id)
    if state is None or state.status != "OPEN" or command.settlement_date < state.processing_date:
        raise DomainError(
            "A data de pagamento já está fechada para processamento.",
            code="cost_payment_date_closed",
        )
    if not is_business_day(command.settlement_date):
        raise DomainError(
            "A data de pagamento precisa ser um dia útil.",
            code="cost_payment_date_not_business_day",
        )
    account = next(
        (
            item
            for item in policy_account_options(payable.policy_id)
            if item.id == payable.payment_account_id
        ),
        None,
    )
    if account is None or account.status != "ACTIVE" or account.currency != payable.currency:
        raise DomainError(
            "A conta pagadora configurada não está ativa para a moeda da obrigação.",
            code="cost_payment_account_invalid",
        )
    asset_id = cash_asset_id(payable.currency)
    if asset_id is None:
        raise DomainError(
            f"Cadastre o ativo de caixa em {payable.currency}.", code="cash_asset_missing"
        )
    remaining = payable.amount - payable.paid_amount
    provider = provider_names([payable.provider_id]).get(payable.provider_id, "Prestador")
    ticket_id = create_cost_payment_ticket(
        actor_id=command.actor_id,
        policy_id=payable.policy_id,
        account_id=payable.payment_account_id,
        cash_asset_id=asset_id,
        settlement_date=command.settlement_date,
        amount=remaining,
        payable_id=payable.id,
        observation=(f"Pagamento de custo · {provider} · {payable.competence_start:%m/%Y}"),
    )
    payable.payment_ticket_id = ticket_id
    payable.payment_scheduled_for = command.settlement_date
    payable.payment_created_by_id = command.actor_id
    payable.save(
        update_fields=[
            "payment_ticket",
            "payment_scheduled_for",
            "payment_created_by",
            "updated_at",
        ]
    )
    return ticket_id
