"""Fachada pública do módulo transactions."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from django.db import models

from maud.modules.transactions.domain.ticket import LegData as LegData
from maud.modules.transactions.features.create_cost_payment_ticket.handler import (
    COST_PAYMENT,
    CreateCostPaymentTicketCommand,
)
from maud.modules.transactions.features.create_cost_payment_ticket.handler import (
    execute as _create_cost_payment_ticket,
)
from maud.modules.transactions.features.create_ticket.handler import CreateTicketCommand
from maud.modules.transactions.features.create_ticket.handler import (
    execute as _create_ticket,
)
from maud.modules.transactions.features.set_capital_movement_account.handler import (
    SetCapitalMovementAccountCommand,
)
from maud.modules.transactions.features.set_capital_movement_account.handler import (
    execute as _set_capital_movement_account,
)
from maud.modules.transactions.models import (
    CapitalMovementAccount,
    PolicyProcessingState,
    TransactionLeg,
    TransactionTicket,
)


@dataclass(frozen=True)
class ProcessingStateView:
    processing_date: date
    status: str


@dataclass(frozen=True)
class ProcessingQueueSnapshot:
    policy_id: UUID
    processing_date: date | None
    status: str
    ticket_count: int
    operation_count: int
    quotation_count: int
    settlement_count: int
    asset_ids: frozenset[UUID]
    exact_price_asset_ids: frozenset[UUID]


def processing_state(policy_id: UUID) -> ProcessingStateView | None:
    state = PolicyProcessingState.objects.filter(policy_id=policy_id).first()
    if state is None:
        return None
    return ProcessingStateView(processing_date=state.processing_date, status=state.status)


def processing_policy_ids(status: str | None = None) -> frozenset[UUID]:
    """Apólices que já possuem estado, opcionalmente filtradas por OPEN/CLOSED."""
    states = PolicyProcessingState.objects.all()
    if status:
        states = states.filter(status=status)
    return frozenset(states.values_list("policy_id", flat=True))


def processing_queue_snapshots(
    policy_ids: tuple[UUID, ...],
) -> dict[UUID, ProcessingQueueSnapshot]:
    """Resumo do dia corrente de várias apólices, sem consulta por linha."""
    states = {
        state.policy_id: state
        for state in PolicyProcessingState.objects.filter(policy_id__in=policy_ids)
    }
    tickets_filter = models.Q(pk__in=[])
    for policy_id, state in states.items():
        tickets_filter |= models.Q(policy_id=policy_id) & (
            models.Q(operation_date=state.processing_date)
            | models.Q(quotation_date=state.processing_date)
            | models.Q(settlement_date=state.processing_date)
        )
    tickets = TransactionTicket.objects.filter(tickets_filter).prefetch_related("legs")
    grouped: dict[UUID, list[TransactionTicket]] = {policy_id: [] for policy_id in policy_ids}
    for ticket in tickets:
        grouped[ticket.policy_id].append(ticket)

    snapshots: dict[UUID, ProcessingQueueSnapshot] = {}
    for policy_id in policy_ids:
        policy_state = states.get(policy_id)
        if policy_state is None:
            snapshots[policy_id] = ProcessingQueueSnapshot(
                policy_id, None, "NOT_STARTED", 0, 0, 0, 0, frozenset(), frozenset()
            )
            continue
        policy_tickets = grouped[policy_id]
        assets: set[UUID] = set()
        exact_assets: set[UUID] = set()
        for ticket in policy_tickets:
            ticket_assets = {leg.asset_id for leg in ticket.legs.all()}
            assets.update(ticket_assets)
            if ticket.quotation_date == policy_state.processing_date:
                exact_assets.update(ticket_assets)
        snapshots[policy_id] = ProcessingQueueSnapshot(
            policy_id=policy_id,
            processing_date=policy_state.processing_date,
            status=policy_state.status,
            ticket_count=len(policy_tickets),
            operation_count=sum(
                ticket.operation_date == policy_state.processing_date for ticket in policy_tickets
            ),
            quotation_count=sum(
                ticket.quotation_date == policy_state.processing_date for ticket in policy_tickets
            ),
            settlement_count=sum(
                ticket.settlement_date == policy_state.processing_date for ticket in policy_tickets
            ),
            asset_ids=frozenset(assets),
            exact_price_asset_ids=frozenset(exact_assets),
        )
    return snapshots


def ticket_effects_on(policy_id: UUID, on: date) -> tuple[dict[str, object], ...]:
    """Boletas que produzem efeito de operação, cotização ou liquidação em um dia."""
    tickets = (
        TransactionTicket.objects.filter(policy_id=policy_id)
        .filter(
            models.Q(operation_date=on) | models.Q(quotation_date=on) | models.Q(settlement_date=on)
        )
        .prefetch_related("legs")
        .order_by("created_at", "id")
    )
    return tuple(
        {
            "ticket_id": ticket.id,
            "transaction_type": ticket.transaction_type,
            "operation_date": ticket.operation_date,
            "quotation_date": ticket.quotation_date,
            "settlement_date": ticket.settlement_date,
            "effects": tuple(
                effect
                for effect, effect_date in (
                    ("OPERATION", ticket.operation_date),
                    ("QUOTATION", ticket.quotation_date),
                    ("SETTLEMENT", ticket.settlement_date),
                )
                if effect_date == on
                and not (ticket.transaction_type == COST_PAYMENT and effect != "SETTLEMENT")
            ),
            "legs": tuple(
                {
                    "leg_id": leg.id,
                    "account_id": leg.account_id,
                    "asset_id": leg.asset_id,
                    "quantity": leg.quantity,
                    "quantity_origin": leg.quantity_origin,
                    "unit_price": leg.unit_price,
                    "financial_amount": leg.financial_amount,
                }
                for leg in ticket.legs.all()
            ),
        }
        for ticket in tickets
    )


def ticket_effects_between(
    policy_id: UUID, start: date, end: date
) -> tuple[dict[str, object], ...]:
    """Efeitos datados das boletas num intervalo inclusivo, para consultas econômicas."""
    tickets = (
        TransactionTicket.objects.filter(policy_id=policy_id)
        .filter(
            models.Q(operation_date__range=(start, end))
            | models.Q(quotation_date__range=(start, end))
            | models.Q(settlement_date__range=(start, end))
        )
        .prefetch_related("legs")
        .order_by("created_at", "id")
    )
    effects: list[dict[str, object]] = []
    for ticket in tickets:
        legs = tuple(
            {
                "leg_id": leg.id,
                "account_id": leg.account_id,
                "asset_id": leg.asset_id,
                "quantity": leg.quantity,
                "quantity_origin": leg.quantity_origin,
                "unit_price": leg.unit_price,
                "financial_amount": leg.financial_amount,
            }
            for leg in ticket.legs.all()
        )
        for stage, effect_date in (
            ("OPERATION", ticket.operation_date),
            ("QUOTATION", ticket.quotation_date),
            ("SETTLEMENT", ticket.settlement_date),
        ):
            if effect_date is None or not start <= effect_date <= end:
                continue
            if ticket.transaction_type == COST_PAYMENT and stage != "SETTLEMENT":
                continue
            effects.append(
                {
                    "ticket_id": ticket.id,
                    "transaction_type": ticket.transaction_type,
                    "operation_date": ticket.operation_date,
                    "quotation_date": ticket.quotation_date,
                    "settlement_date": ticket.settlement_date,
                    "policy_share_quantity": ticket.policy_share_quantity,
                    "stage": stage,
                    "effect_date": effect_date,
                    "legs": legs,
                }
            )
    stage_order = {"OPERATION": 0, "QUOTATION": 1, "SETTLEMENT": 2}
    effects.sort(
        key=lambda item: (
            item["effect_date"],
            stage_order[str(item["stage"])],
            str(item["ticket_id"]),
        )
    )
    return tuple(effects)


def replace_calculated_values(
    policy_id: UUID,
    on: date,
    *,
    leg_quantities: dict[UUID, Decimal],
    policy_share_quantities: dict[UUID, Decimal],
) -> None:
    """Persiste somente resultados recalculáveis produzidos na cotização/fechamento."""
    legs = TransactionLeg.objects.filter(
        id__in=leg_quantities,
        ticket__policy_id=policy_id,
        ticket__quotation_date=on,
        quantity_origin="CALCULATED",
    )
    for leg in legs:
        leg.quantity = leg_quantities[leg.id]
        leg.save(update_fields=["quantity"])
    tickets = TransactionTicket.objects.filter(
        id__in=policy_share_quantities,
        policy_id=policy_id,
        settlement_date=on,
        transaction_type__in=["CONTRIBUTION", "REDEMPTION"],
    )
    for ticket in tickets:
        ticket.policy_share_quantity = policy_share_quantities[ticket.id]
        ticket.save(update_fields=["policy_share_quantity", "updated_at"])


def lock_processing_policy(policy_id: UUID) -> None:
    """Serializa escritores econômicos da apólice dentro da transação chamadora."""
    PolicyProcessingState.objects.select_for_update().get(policy_id=policy_id)


def advance_processing_day(
    policy_id: UUID, *, current_date: date, next_date: date, actor_id: int
) -> None:
    """Avança o cursor operacional depois de concluir atomicamente o dia corrente."""
    state = PolicyProcessingState.objects.select_for_update().get(policy_id=policy_id)
    if state.processing_date != current_date or state.status != "OPEN":
        raise RuntimeError("O dia corrente mudou durante o processamento.")
    state.processing_date = next_date
    state.status = "OPEN"
    state.updated_by_id = actor_id
    state.save(update_fields=["processing_date", "status", "updated_by", "updated_at"])


def rewind_processing_day(policy_id: UUID, *, target_date: date, actor_id: int) -> None:
    """Reposiciona o único cursor no primeiro dia que será reconstruído."""
    state = PolicyProcessingState.objects.select_for_update().get(policy_id=policy_id)
    state.processing_date = target_date
    state.status = "OPEN"
    state.updated_by_id = actor_id
    state.save(update_fields=["processing_date", "status", "updated_by", "updated_at"])


def initialize_processing_day(policy_id: UUID, *, processing_date: date, actor_id: int) -> None:
    """Abre o primeiro dia operacional por uma tela de módulo superior."""
    from maud.modules.transactions.features.change_processing_state.handler import (
        ChangeProcessingStateCommand,
        execute,
    )

    execute(ChangeProcessingStateCommand(actor_id, policy_id, processing_date, "OPEN"))


def create_cost_payment_ticket(
    *,
    actor_id: int,
    policy_id: UUID,
    account_id: UUID,
    cash_asset_id: UUID,
    settlement_date: date,
    amount: Decimal,
    payable_id: UUID,
    observation: str,
) -> UUID:
    """Boleta interna de pagamento; não passa pelo formulário de boletas manuais."""
    response = _create_cost_payment_ticket(
        CreateCostPaymentTicketCommand(
            actor_id=actor_id,
            policy_id=policy_id,
            account_id=account_id,
            cash_asset_id=cash_asset_id,
            settlement_date=settlement_date,
            amount=amount,
            payable_id=payable_id,
            observation=observation,
        )
    )
    return response.id


__all__ = [
    "COST_PAYMENT",
    "ProcessingQueueSnapshot",
    "ProcessingStateView",
    "advance_processing_day",
    "create_cost_payment_ticket",
    "initialize_processing_day",
    "lock_processing_policy",
    "processing_policy_ids",
    "processing_queue_snapshots",
    "processing_state",
    "replace_calculated_values",
    "rewind_processing_day",
    "ticket_effects_between",
    "ticket_effects_on",
]


def capital_movement_account_id(policy_id: UUID, currency: str) -> UUID | None:
    """A conta padrão de aportes e resgates da apólice nessa moeda, se configurada."""
    return (
        CapitalMovementAccount.objects.filter(policy_id=policy_id, currency_id=currency)
        .values_list("account_id", flat=True)
        .first()
    )


def set_capital_movement_account(policy_id: UUID, currency: str, account_id: UUID) -> None:
    """Configura a conta padrão de aportes e resgates (mesma slice da tela e da API)."""
    _set_capital_movement_account(
        SetCapitalMovementAccountCommand(
            policy_id=policy_id, currency=currency, account_id=account_id
        )
    )


def create_ticket(
    *,
    actor_id: int,
    policy_id: UUID,
    transaction_type: str,
    operation_date: date,
    settlement_date: date,
    legs: tuple[LegData, ...],
    source_provider: str = "",
    source_locator: str = "",
) -> UUID:
    """Registra uma boleta no dia aberto (mesma slice da tela e da API); devolve o id."""
    ticket = _create_ticket(
        CreateTicketCommand(
            actor_id=actor_id,
            policy_id=policy_id,
            transaction_type=transaction_type,
            operation_date=operation_date,
            settlement_date=settlement_date,
            legs=legs,
            source_provider=source_provider,
            source_locator=source_locator,
        )
    )
    return ticket.id


def ticket_locators(policy_id: UUID, source_provider: str) -> frozenset[str]:
    """Localizadores já usados por uma origem na apólice (não lançar a mesma boleta duas vezes)."""
    return frozenset(
        TransactionTicket.objects.filter(
            policy_id=policy_id, source_provider=source_provider
        ).values_list("source_locator", flat=True)
    )


def capital_movement_ticket_count(policy_id: UUID, operation_date: date) -> int:
    """Quantas boletas de aporte e resgate a apólice tem nesse dia."""
    return TransactionTicket.objects.filter(
        policy_id=policy_id,
        operation_date=operation_date,
        transaction_type__in=("CONTRIBUTION", "REDEMPTION"),
    ).count()
