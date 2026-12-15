"""Processa ou reconstrói um intervalo, confirmando cada dia separadamente."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from maud.modules.assets.api import asset_views, latest_asset_prices
from maud.modules.positions.domain.business_calendar import business_days, next_business_day
from maud.modules.positions.models import (
    ClosedObligation,
    ClosedPosition,
    DailyClosing,
    ProcessingRun,
)
from maud.modules.products.api import (
    delete_policy_prices_from,
    open_preliminary_policy_price,
    policy_view,
    replace_policy_price,
)
from maud.modules.transactions.api import (
    advance_processing_day,
    lock_processing_policy,
    processing_state,
    replace_calculated_values,
    rewind_processing_day,
    ticket_effects_on,
)
from maud.shared.errors import DomainError, NotFoundError

QUANTUM = Decimal("0.000000000001")


@dataclass(frozen=True)
class ProcessDailyRangeCommand:
    actor_id: int
    policy_id: UUID
    target_date: date
    start_date: date | None = None
    reason: str = ""

    @property
    def reprocessing(self) -> bool:
        return self.start_date is not None


@dataclass
class _Lot:
    account_id: UUID
    asset_id: UUID
    open_date: date
    open_price: Decimal | None
    quantity: Decimal
    sequence: str = ""


def _quantity(raw: object) -> Decimal | None:
    return cast(Decimal | None, raw)


def _apply(
    lots: list[_Lot],
    *,
    account_id: UUID,
    asset_id: UUID,
    quantity: Decimal,
    on: date,
    price: Decimal | None,
    cash: bool,
) -> None:
    if quantity > 0:
        existing = next(
            (
                item
                for item in lots
                if item.account_id == account_id
                and item.asset_id == asset_id
                and (cash or (item.open_date == on and item.open_price == price))
            ),
            None,
        )
        if existing:
            existing.quantity += quantity
            return
        lots.append(_Lot(account_id, asset_id, on, price, quantity, str(len(lots))))
        return
    remaining = -quantity
    candidates = sorted(
        (
            item
            for item in lots
            if item.account_id == account_id and item.asset_id == asset_id and item.quantity > 0
        ),
        key=lambda item: (item.open_date, item.sequence),
    )
    for lot in candidates:
        consumed = min(lot.quantity, remaining)
        lot.quantity -= consumed
        remaining -= consumed
        if remaining == 0:
            break
    if remaining > 0:
        raise DomainError(
            "A posição não possui quantidade suficiente.", code="position_insufficient"
        )


def _previous(
    policy_id: UUID, on: date
) -> tuple[list[_Lot], dict[UUID, tuple[UUID, str, Decimal]], DailyClosing | None]:
    closing = (
        DailyClosing.objects.filter(policy_id=policy_id, closing_date__lt=on)
        .order_by("-closing_date")
        .first()
    )
    if closing is None:
        return [], {}, None
    lots = [
        _Lot(
            item.account_id,
            item.asset_id,
            item.open_date,
            item.open_price,
            item.quantity,
            str(item.id),
        )
        for item in closing.positions.all()
    ]
    obligations = {
        item.ticket_id: (item.account_id, item.currency, item.amount)
        for item in closing.obligations.all()
    }
    return lots, obligations, closing


@transaction.atomic
def _process_day(run: ProcessingRun, on: date, *, advance: bool) -> DailyClosing:
    lock_processing_policy(run.policy_id)
    policy = policy_view(run.policy_id)
    if policy is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")
    if run.mode == ProcessingRun.Mode.REPROCESS:
        DailyClosing.objects.filter(policy_id=run.policy_id, closing_date=on).delete()
    elif DailyClosing.objects.filter(policy_id=run.policy_id, closing_date=on).exists():
        raise DomainError("O dia já possui fechamento.", code="closing_already_exists")

    lots, obligations, previous = _previous(run.policy_id, on)
    raw_tickets = cast(tuple[dict[str, Any], ...], ticket_effects_on(run.policy_id, on))
    asset_ids = {leg["asset_id"] for ticket in raw_tickets for leg in ticket["legs"]}
    asset_ids.update(item.asset_id for item in lots)
    assets = asset_views(asset_ids)
    prices = latest_asset_prices(
        {asset_id for asset_id in asset_ids if assets[asset_id].family != "CASH"}, on
    )
    warnings: list[str] = []
    calculated_legs: dict[UUID, Decimal] = {}
    share_results: dict[UUID, Decimal] = {}
    share_delta = Decimal("0")

    for ticket in raw_tickets:
        ticket_type = str(ticket["transaction_type"])
        legs = cast(tuple[dict[str, Any], ...], ticket["legs"])
        fund_ticket = any(assets[leg["asset_id"]].is_open_ended_fund for leg in legs)

        def resolved(leg: dict[str, Any], current_ticket_type: str = ticket_type) -> Decimal:
            value = _quantity(leg["quantity"])
            if value is not None and leg["quantity_origin"] != "CALCULATED":
                return value
            asset = assets[leg["asset_id"]]
            amount = cast(Decimal | None, leg["financial_amount"])
            if asset.family == "CASH":
                if value is not None:
                    return value
                if amount is None:
                    raise DomainError(
                        "Financeiro calculado não informado.", code="financial_missing"
                    )
                result = -amount if current_ticket_type == "BUY" else amount
            else:
                price = prices.get(asset.id)
                if price is None or price.price_date != on:
                    raise DomainError(
                        f"{asset.short_name}: a cotização exige preço na data exata.",
                        code="exact_price_missing",
                    )
                if amount is None:
                    raise DomainError(
                        "Financeiro da cotização não informado.", code="financial_missing"
                    )
                result = (amount / price.price).quantize(QUANTUM)
                if current_ticket_type == "SELL":
                    result = -result
            calculated_legs[cast(UUID, leg["leg_id"])] = result
            return result

        cash_leg = next((leg for leg in legs if assets[leg["asset_id"]].family == "CASH"), None)
        asset_legs = [leg for leg in legs if assets[leg["asset_id"]].family != "CASH"]
        for stage in cast(tuple[str, ...], ticket["effects"]):
            applicable: list[dict[str, Any]]
            if ticket_type == "TRANSFER" and stage == "OPERATION":
                applicable = list(legs)
            elif ticket_type in {"CONTRIBUTION", "REDEMPTION"} and stage == "SETTLEMENT":
                applicable = [cash_leg] if cash_leg else []
            elif ticket_type in {"BUY", "SELL"} and (
                (not fund_ticket and stage == "OPERATION") or (fund_ticket and stage == "QUOTATION")
            ):
                applicable = asset_legs
            elif ticket_type in {"BUY", "SELL"} and stage == "SETTLEMENT":
                applicable = [cash_leg] if cash_leg else []
            else:
                applicable = []
            for leg in applicable:
                if leg is None:
                    continue
                asset = assets[leg["asset_id"]]
                quantity = resolved(leg)
                unit_price = cast(Decimal | None, leg["unit_price"])
                if unit_price is None and asset.family != "CASH" and asset.id in prices:
                    unit_price = prices[asset.id].price
                _apply(
                    lots,
                    account_id=leg["account_id"],
                    asset_id=asset.id,
                    quantity=quantity,
                    on=on,
                    price=Decimal("1") if asset.family == "CASH" else unit_price,
                    cash=asset.family == "CASH",
                )

            ticket_id = cast(UUID, ticket["ticket_id"])
            if ticket_type in {"BUY", "SELL"} and cash_leg is not None:
                cash_quantity = resolved(cash_leg)
                if not fund_ticket and stage == "OPERATION":
                    obligations[ticket_id] = (
                        cash_leg["account_id"],
                        policy.currency,
                        cash_quantity,
                    )
                elif not fund_ticket and stage == "SETTLEMENT":
                    obligations.pop(ticket_id, None)
                elif fund_ticket and ticket_type == "BUY" and stage == "SETTLEMENT":
                    obligations[ticket_id] = (
                        cash_leg["account_id"],
                        policy.currency,
                        -cash_quantity,
                    )
                elif fund_ticket and ticket_type == "BUY" and stage == "QUOTATION":
                    obligations.pop(ticket_id, None)
                elif fund_ticket and ticket_type == "SELL" and stage == "QUOTATION":
                    obligations[ticket_id] = (
                        cash_leg["account_id"],
                        policy.currency,
                        cash_quantity,
                    )
                elif fund_ticket and ticket_type == "SELL" and stage == "SETTLEMENT":
                    obligations.pop(ticket_id, None)

            if ticket_type in {"CONTRIBUTION", "REDEMPTION"} and stage == "SETTLEMENT" and cash_leg:
                amount = abs(resolved(cash_leg))
                reference_price = previous.unit_price if previous else Decimal("100")
                shares = (amount / reference_price).quantize(QUANTUM)
                signed = shares if ticket_type == "CONTRIBUTION" else -shares
                share_delta += signed
                share_results[ticket_id] = shares

    lots = [item for item in lots if item.quantity != 0]
    foreign_obligation = next(
        (currency for _, currency, _ in obligations.values() if currency != policy.currency),
        None,
    )
    if foreign_obligation:
        raise DomainError(
            f"Falta taxa de câmbio de {foreign_obligation} para {policy.currency}.",
            code="exchange_rate_missing",
        )
    nav = sum(
        (amount for _, currency, amount in obligations.values() if currency == policy.currency),
        Decimal("0"),
    )
    for lot in lots:
        asset = assets[lot.asset_id]
        if asset.currency != policy.currency:
            raise DomainError(
                f"{asset.short_name}: falta taxa de câmbio para a moeda-base {policy.currency}.",
                code="exchange_rate_missing",
            )
        if asset.family == "CASH":
            current_price = Decimal("1")
        else:
            price = prices.get(asset.id)
            if price is None:
                raise DomainError(
                    f"{asset.short_name}: preço não encontrado.", code="price_missing"
                )
            current_price = price.price
            if price.price_date < on:
                warnings.append(f"{asset.short_name}: usando preço de {price.price_date:%d/%m/%Y}.")
        nav += lot.quantity * current_price

    previous_shares = previous.share_quantity if previous else Decimal("0")
    shares = previous_shares + share_delta
    if shares <= 0 or nav <= 0:
        raise DomainError(
            "O fechamento resultaria em patrimônio ou cotas não positivos.",
            code="closing_nonpositive",
        )
    unit_price = (nav / shares).quantize(QUANTUM)
    closing = DailyClosing.objects.create(
        policy_id=run.policy_id,
        run=run,
        closing_date=on,
        status="FINAL",
        net_asset_value=nav.quantize(QUANTUM),
        share_quantity=shares.quantize(QUANTUM),
        unit_price=unit_price,
        warnings=warnings,
    )
    for lot in lots:
        asset = assets[lot.asset_id]
        price = prices.get(asset.id)
        if asset.family == "CASH":
            current_price = Decimal("1")
            price_type = ""
            price_date = on
        else:
            if price is None:
                raise RuntimeError("Preço validado deixou de estar disponível.")
            current_price = price.price
            price_type = price.price_type
            price_date = price.price_date
        ClosedPosition.objects.create(
            closing=closing,
            account_id=lot.account_id,
            asset_id=lot.asset_id,
            position_date=on,
            open_date=lot.open_date,
            open_price=lot.open_price,
            adjusted_open_price=lot.open_price,
            quantity=lot.quantity.quantize(QUANTUM),
            current_price=current_price,
            price_type=price_type,
            price_reference_date=price_date,
        )
    for ticket_id, (account_id, currency, amount) in obligations.items():
        ClosedObligation.objects.create(
            closing=closing,
            ticket_id=ticket_id,
            account_id=account_id,
            currency=currency,
            amount=amount,
        )
    replace_calculated_values(
        run.policy_id,
        on,
        leg_quantities=calculated_legs,
        policy_share_quantities=share_results,
    )
    replace_policy_price(run.policy_id, on, unit_price)
    if advance:
        next_date = next_business_day(on)
        advance_processing_day(
            run.policy_id,
            current_date=on,
            next_date=next_date,
            actor_id=run.created_by_id,
        )
        open_preliminary_policy_price(run.policy_id, next_date)
    return closing


@transaction.atomic
def _rewind_reprocessing(run: ProcessingRun) -> None:
    """Descarta a cauda antiga e deixa o primeiro dia da revisão aberto."""
    lock_processing_policy(run.policy_id)
    DailyClosing.objects.filter(policy_id=run.policy_id, closing_date__gte=run.start_date).delete()
    delete_policy_prices_from(run.policy_id, run.start_date)
    rewind_processing_day(
        run.policy_id,
        target_date=run.start_date,
        actor_id=run.created_by_id,
    )
    open_preliminary_policy_price(run.policy_id, run.start_date)


def _new_run(
    command: ProcessDailyRangeCommand, *, status: str = ProcessingRun.Status.RUNNING
) -> ProcessingRun:
    policy = policy_view(command.policy_id)
    if policy is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")
    state = processing_state(command.policy_id)
    if ProcessingRun.objects.filter(
        policy_id=command.policy_id,
        status__in=[ProcessingRun.Status.QUEUED, ProcessingRun.Status.RUNNING],
    ).exists():
        raise DomainError(
            "A apólice já possui processamento aguardando ou em andamento.",
            code="processing_already_active",
        )
    if command.reprocessing:
        if state is None:
            raise DomainError("Configure o primeiro dia da apólice.", code="processing_not_started")
        if not command.reason.strip():
            raise DomainError(
                "Informe o motivo do reprocessamento.", code="reprocessing_reason_required"
            )
        start = cast(date, command.start_date)
        mode = ProcessingRun.Mode.REPROCESS
    else:
        if state is None or state.status != "OPEN":
            raise DomainError("Abra o dia antes de processar.", code="processing_not_open")
        start = state.processing_date
        mode = ProcessingRun.Mode.NORMAL
    if start > command.target_date:
        raise DomainError(
            "A data inicial não pode superar a data-alvo.", code="processing_range_invalid"
        )
    days = business_days(start, command.target_date)
    if not days or days[0] != start:
        raise DomainError(
            "A data inicial precisa ser um dia útil.", code="processing_start_not_business_day"
        )
    run = ProcessingRun.objects.create(
        policy_id=command.policy_id,
        mode=mode,
        start_date=start,
        target_date=command.target_date,
        reason=command.reason.strip(),
        created_by_id=command.actor_id,
        status=status,
    )
    return run


def _execute_run(run: ProcessingRun) -> ProcessingRun:
    days = business_days(run.start_date, run.target_date)
    run.status = ProcessingRun.Status.RUNNING
    run.save(update_fields=["status"])
    if run.mode == ProcessingRun.Mode.REPROCESS:
        _rewind_reprocessing(run)
    try:
        for day in days:
            _process_day(run, day, advance=True)
            run.last_completed_date = day
            run.save(update_fields=["last_completed_date"])
    except (DomainError, NotFoundError, RuntimeError) as error:
        run.status = ProcessingRun.Status.FAILED
        run.failed_date = day
        run.error_code = getattr(error, "code", "processing_error")
        run.error_message = getattr(error, "message", str(error))
        run.finished_at = timezone.now()
        run.save(
            update_fields=["status", "failed_date", "error_code", "error_message", "finished_at"]
        )
        return run
    run.status = ProcessingRun.Status.COMPLETED
    run.finished_at = timezone.now()
    run.save(update_fields=["status", "finished_at"])
    return run


def execute(command: ProcessDailyRangeCommand) -> ProcessingRun:
    return _execute_run(_new_run(command))


def enqueue(command: ProcessDailyRangeCommand) -> ProcessingRun:
    """Valida e persiste uma execução para o Worker, sem bloquear a requisição web."""
    return _new_run(command, status=ProcessingRun.Status.QUEUED)


def execute_next_queued() -> ProcessingRun | None:
    """Executa a solicitação mais antiga ainda não iniciada."""
    run = (
        ProcessingRun.objects.filter(status=ProcessingRun.Status.QUEUED)
        .order_by("created_at")
        .first()
    )
    return _execute_run(run) if run else None
