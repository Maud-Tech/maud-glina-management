"""Processa ou reconstrói um intervalo, confirmando cada dia separadamente."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from maud.modules.accounts.api import (
    cost_payment_account_id,
    cost_rules_on,
    policy_account_options,
)
from maud.modules.assets.api import (
    AssetEventView,
    AssetPriceView,
    ExchangeRateView,
    asset_views,
    cash_asset_id,
    current_asset_events,
    latest_asset_prices,
    latest_exchange_rates,
)
from maud.modules.positions.domain.asset_events import (
    SUPPORTED_CASH_INCOME_TYPES,
    EligibleLot,
    allocate_cash_income,
)
from maud.modules.positions.domain.business_calendar import business_days, next_business_day
from maud.modules.positions.domain.costs import calculate_daily_cost
from maud.modules.positions.models import (
    AssetEventEffect,
    ClosedAssetEventRight,
    ClosedObligation,
    ClosedPosition,
    CostPayable,
    DailyClosing,
    DailyCostAccrual,
    ProcessingRun,
)
from maud.modules.products.api import (
    delete_policy_prices_from,
    open_preliminary_policy_price,
    policy_view,
    replace_policy_price,
)
from maud.modules.transactions.api import (
    COST_PAYMENT,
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


@dataclass(frozen=True)
class _ValuationPrice:
    value: Decimal
    price_type: str
    reference_date: date


@dataclass(frozen=True)
class _EventRight:
    event_id: UUID
    economic_id: UUID
    account_id: UUID
    asset_id: UUID
    currency: str
    recognition_date: date
    expected_settlement_date: date | None
    effective_settlement_date: date | None
    eligible_quantity: Decimal
    amount: Decimal
    allocations: list[dict[str, str | None]]


@dataclass(frozen=True)
class _PendingEventEffect:
    event_id: UUID
    economic_id: UUID
    account_id: UUID
    asset_id: UUID
    stage: str
    currency: str
    eligible_quantity: Decimal
    amount: Decimal
    allocations: list[dict[str, str | None]]


class _ExchangeRates:
    """Cotações usadas por um fechamento, com aviso único para taxa carregada."""

    def __init__(self, on: date, warnings: list[str]) -> None:
        self.on = on
        self.warnings = warnings
        self.cache: dict[tuple[str, str], ExchangeRateView | None] = {}

    def quote(self, source: str, target: str) -> ExchangeRateView:
        pair = (source, target)
        if pair not in self.cache:
            self.cache[pair] = latest_exchange_rates({pair}, self.on).get(pair)
        quote = self.cache[pair]
        if quote is None:
            raise DomainError(
                f"Falta taxa de câmbio de {source} para {target}.",
                code="exchange_rate_missing",
            )
        if quote.price_date < self.on:
            message = f"Câmbio {source}/{target}: usando taxa de {quote.price_date:%d/%m/%Y}."
            if message not in self.warnings:
                self.warnings.append(message)
        return quote

    def convert(self, amount: Decimal, source: str, target: str) -> Decimal:
        return amount * self.quote(source, target).rate


def _valuation_price(
    asset: Any,
    price: AssetPriceView | None,
    *,
    policy_currency: str,
    exchange: _ExchangeRates,
    on: date,
) -> _ValuationPrice:
    if asset.family == "CASH":
        quote = exchange.quote(asset.currency, policy_currency)
        return _ValuationPrice(quote.rate, quote.price_type, quote.price_date)
    if price is None:
        raise DomainError(f"{asset.short_name}: preço não encontrado.", code="price_missing")
    value = exchange.convert(price.price, price.currency, policy_currency)
    if price.price_date < on:
        message = f"{asset.short_name}: usando preço de {price.price_date:%d/%m/%Y}."
        if message not in exchange.warnings:
            exchange.warnings.append(message)
    quote = exchange.quote(price.currency, policy_currency)
    return _ValuationPrice(value, price.price_type, min(price.price_date, quote.price_date))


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
) -> tuple[
    list[_Lot],
    dict[UUID, tuple[UUID, str, Decimal]],
    list[_EventRight],
    DailyClosing | None,
]:
    closing = (
        DailyClosing.objects.filter(policy_id=policy_id, closing_date__lt=on)
        .order_by("-closing_date")
        .first()
    )
    if closing is None:
        return [], {}, [], None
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
    rights = [
        _EventRight(
            event_id=item.event_id,
            economic_id=item.economic_id,
            account_id=item.account_id,
            asset_id=item.asset_id,
            currency=item.currency,
            recognition_date=item.recognition_date,
            expected_settlement_date=item.expected_settlement_date,
            effective_settlement_date=item.effective_settlement_date,
            eligible_quantity=item.eligible_quantity,
            amount=item.amount,
            allocations=cast(list[dict[str, str | None]], item.allocations),
        )
        for item in closing.asset_event_rights.all()
    ]
    return lots, obligations, rights, closing


def _event_dates(event: AssetEventView) -> tuple[date, date | None, date | None]:
    recognition = event.recognition_date or next_business_day(event.record_date)
    expected = event.expected_settlement_date
    effective = event.effective_settlement_date
    if event.legacy_settlement_date is not None:
        if event.status == "SETTLED" and effective is None:
            effective = event.legacy_settlement_date
        elif event.status != "SETTLED" and expected is None:
            expected = event.legacy_settlement_date
    return recognition, expected, effective


def _allocation_payload(items: tuple[Any, ...]) -> list[dict[str, str | None]]:
    return [
        {
            "sequence": item.sequence,
            "open_date": item.open_date,
            "open_price": str(item.open_price) if item.open_price is not None else None,
            "quantity": str(item.quantity),
            "amount": str(item.amount),
        }
        for item in items
    ]


def _eligible_lots(
    policy_id: UUID, event: AssetEventView
) -> dict[UUID, tuple[EligibleLot, ...]] | None:
    record_closing = (
        DailyClosing.objects.filter(policy_id=policy_id, closing_date__lte=event.record_date)
        .order_by("-closing_date")
        .first()
    )
    if record_closing is None:
        return None
    grouped: dict[UUID, list[EligibleLot]] = {}
    positions = record_closing.positions.filter(asset_id=event.asset_id, quantity__gt=0).order_by(
        "account_id", "open_date", "id"
    )
    for position in positions:
        grouped.setdefault(position.account_id, []).append(
            EligibleLot(
                sequence=str(position.id),
                open_date=position.open_date.isoformat(),
                open_price=position.open_price,
                quantity=position.quantity,
            )
        )
    return {account_id: tuple(items) for account_id, items in grouped.items()}


def _event_problem(event: AssetEventView, message: str, code: str) -> DomainError:
    return DomainError(f"Evento {event.id} ({event.event_type}): {message}", code=code)


def _recognize_asset_events(
    *,
    on: date,
    policy_id: UUID,
    policy_currency: str,
    events: tuple[AssetEventView, ...],
    lots: list[_Lot],
    prices: dict[UUID, AssetPriceView],
    rights: list[_EventRight],
) -> list[_PendingEventEffect]:
    effects: list[_PendingEventEffect] = []
    account_currencies = {item.id: item.currency for item in policy_account_options(policy_id)}
    existing = {(right.economic_id, right.account_id) for right in rights}
    for event in events:
        recognition, expected, effective = _event_dates(event)
        if recognition != on or event.canceled:
            continue
        eligible = _eligible_lots(policy_id, event)
        if eligible is None:
            if any(item.asset_id == event.asset_id and item.quantity > 0 for item in lots):
                raise _event_problem(
                    event,
                    "não há fechamento histórico suficiente para comprovar a posição na Data COM.",
                    "asset_event_position_history_missing",
                )
            continue
        if not eligible:
            continue
        if event.status == "EXPECTED":
            raise _event_problem(
                event,
                "a previsão chegou ao reconhecimento sem confirmação ou cancelamento.",
                "asset_event_expected_unresolved",
            )
        if event.event_type not in SUPPORTED_CASH_INCOME_TYPES:
            code = (
                "asset_event_amortization_unsupported"
                if event.event_type == "AMORTIZATION"
                else "asset_event_linked_ticket_missing"
                if event.event_type in {"MATURITY", "REDEMPTION"}
                else "asset_event_type_unsupported"
            )
            raise _event_problem(event, "o tipo confirmado não possui aplicação automática.", code)
        if event.gross_amount_per_unit is None or event.gross_amount_per_unit <= 0:
            raise _event_problem(
                event,
                "informe o valor bruto positivo por unidade; percentual isolado não é suficiente.",
                "asset_event_amount_per_unit_missing",
            )
        if event.currency is None or event.currency_decimal_places is None:
            raise _event_problem(
                event, "informe a moeda do evento.", "asset_event_currency_missing"
            )
        if event.currency != policy_currency:
            raise _event_problem(
                event,
                f"a moeda {event.currency} difere da moeda da apólice {policy_currency}.",
                "asset_event_currency_incompatible",
            )
        if event.status == "SETTLED" and effective is None:
            raise _event_problem(
                event,
                "a liquidação confirmada exige data efetiva.",
                "asset_event_effective_settlement_missing",
            )
        remaining = any(item.asset_id == event.asset_id and item.quantity > 0 for item in lots)
        price = prices.get(event.asset_id)
        if remaining and (price is None or price.price_date != on):
            raise _event_problem(
                event,
                "a posição remanescente exige preço bruto na data de reconhecimento.",
                "asset_event_ex_price_missing",
            )
        for account_id, eligible_account_lots in eligible.items():
            if (event.economic_id, account_id) in existing:
                continue
            if account_currencies.get(account_id) != event.currency:
                raise _event_problem(
                    event,
                    "a moeda da conta beneficiária é incompatível com a moeda do evento.",
                    "asset_event_account_currency_incompatible",
                )
            allocations = allocate_cash_income(
                eligible_account_lots,
                event.gross_amount_per_unit,
                event.currency_decimal_places,
            )
            amount = sum((item.amount for item in allocations), Decimal("0"))
            quantity = sum((item.quantity for item in allocations), Decimal("0"))
            if amount <= 0:
                raise _event_problem(
                    event,
                    "o valor quantizado do direito é zero.",
                    "asset_event_amount_rounds_to_zero",
                )
            payload = _allocation_payload(allocations)
            rights.append(
                _EventRight(
                    event.id,
                    event.economic_id,
                    account_id,
                    event.asset_id,
                    event.currency,
                    recognition,
                    expected,
                    effective,
                    quantity,
                    amount,
                    payload,
                )
            )
            effects.append(
                _PendingEventEffect(
                    event.id,
                    event.economic_id,
                    account_id,
                    event.asset_id,
                    AssetEventEffect.Stage.RECOGNITION,
                    event.currency,
                    quantity,
                    amount,
                    payload,
                )
            )
            existing.add((event.economic_id, account_id))
    return effects


def _settle_asset_events(
    *,
    on: date,
    events: tuple[AssetEventView, ...],
    rights: list[_EventRight],
    lots: list[_Lot],
    warnings: list[str],
) -> tuple[list[_EventRight], list[_PendingEventEffect], set[UUID]]:
    current = {event.economic_id: event for event in events}
    remaining: list[_EventRight] = []
    effects: list[_PendingEventEffect] = []
    cash_ids: set[UUID] = set()
    for right in rights:
        event = current.get(right.economic_id)
        if event is None or event.id != right.event_id or event.canceled:
            raise DomainError(
                f"Evento {right.economic_id}: revisão ou cancelamento exige reprocessar "
                "desde o reconhecimento.",
                code="asset_event_reprocessing_required",
            )
        _, expected, effective = _event_dates(event)
        if event.status == "SETTLED" and effective is None:
            raise _event_problem(
                event,
                "a liquidação confirmada exige data efetiva.",
                "asset_event_effective_settlement_missing",
            )
        if event.status == "SETTLED" and effective is not None and effective < on:
            raise _event_problem(
                event,
                "a confirmação retroativa exige reprocessar desde a data efetiva.",
                "asset_event_reprocessing_required",
            )
        if event.status == "SETTLED" and effective == on:
            cash_id = cash_asset_id(right.currency)
            if cash_id is None:
                raise _event_problem(
                    event,
                    f"não existe ativo de caixa para {right.currency}.",
                    "asset_event_cash_asset_missing",
                )
            cash_ids.add(cash_id)
            _apply(
                lots,
                account_id=right.account_id,
                asset_id=cash_id,
                quantity=right.amount,
                on=on,
                price=Decimal("1"),
                cash=True,
            )
            effects.append(
                _PendingEventEffect(
                    event.id,
                    right.economic_id,
                    right.account_id,
                    right.asset_id,
                    AssetEventEffect.Stage.SETTLEMENT,
                    right.currency,
                    right.eligible_quantity,
                    right.amount,
                    right.allocations,
                )
            )
            continue
        if expected is not None and expected < on:
            warning = (
                f"Evento {event.id} ({event.event_type}): crédito previsto para "
                f"{expected:%d/%m/%Y} continua em aberto."
            )
            if warning not in warnings:
                warnings.append(warning)
        remaining.append(
            _EventRight(
                event.id,
                right.economic_id,
                right.account_id,
                right.asset_id,
                right.currency,
                right.recognition_date,
                expected,
                effective,
                right.eligible_quantity,
                right.amount,
                right.allocations,
            )
        )
    return remaining, effects, cash_ids


def _month_bounds(on: date) -> tuple[date, date, int]:
    first = on.replace(day=1)
    next_month = date(on.year + 1, 1, 1) if on.month == 12 else date(on.year, on.month + 1, 1)
    last = date.fromordinal(next_month.toordinal() - 1)
    return first, last, len(business_days(first, last))


def _account_values(closing: DailyClosing | None) -> dict[UUID, Decimal]:
    if closing is None:
        return {}
    values: dict[UUID, Decimal] = {}
    for position in closing.positions.all():
        price = position.current_price or Decimal("0")
        values[position.account_id] = values.get(position.account_id, Decimal("0")) + (
            position.quantity * price
        )
    return values


def _accrue_costs(
    run: ProcessingRun,
    on: date,
    previous: DailyClosing | None,
    policy_currency: str,
    exchange: _ExchangeRates,
) -> bool:
    """Reconhece o custo de D sobre D-1 e consolida a competência no último útil."""
    first, last, days_in_month = _month_bounds(on)
    last_business_day = next_business_day(on).month != on.month
    if previous is not None:
        account_values = _account_values(previous)
        for rule in cost_rules_on(run.policy_id, on):
            policy_base = (
                previous.net_asset_value
                if rule.account_id is None
                else account_values.get(rule.account_id, Decimal("0"))
            )
            base = exchange.convert(policy_base, policy_currency, rule.currency)
            cost = calculate_daily_cost(
                base=base,
                annual_rate_pct=rule.variable_rate_pct,
                convention=rule.rate_convention,
                day_count_basis=rule.day_count_basis,
                business_days_in_month=days_in_month,
                minimum_monthly=rule.minimum_amount,
                fixed_amount=rule.fixed_amount,
                fixed_period=rule.fixed_period,
            )
            DailyCostAccrual.objects.create(
                policy_id=run.policy_id,
                run=run,
                fee_schedule_id=rule.id,
                provider_id=rule.provider_id,
                account_id=rule.account_id,
                reference_date=on,
                currency=rule.currency,
                calculation_base=base.quantize(QUANTUM),
                annual_rate_pct=rule.variable_rate_pct,
                daily_factor=cost.factor,
                variable_amount=cost.variable_amount,
                minimum_amount=cost.minimum_amount,
                fixed_amount=cost.fixed_amount,
                prorate_partial_periods=rule.prorate_partial_periods,
                accrued_amount=cost.accrued_amount,
            )
    if not last_business_day:
        return False
    accrued = DailyCostAccrual.objects.filter(
        policy_id=run.policy_id,
        reference_date__gte=first,
        reference_date__lte=last,
    )
    by_schedule: dict[UUID, list[DailyCostAccrual]] = {}
    for item in accrued:
        by_schedule.setdefault(item.fee_schedule_id, []).append(item)
    for items in by_schedule.values():
        if items[0].prorate_partial_periods:
            continue
        variable_charged = sum(
            (item.accrued_amount - item.fixed_amount for item in items), Decimal("0")
        )
        fixed_charged = sum((item.fixed_amount for item in items), Decimal("0"))
        expected_minimum = items[0].minimum_amount * days_in_month
        expected_fixed = items[0].fixed_amount * days_in_month
        adjustment = max(Decimal("0"), expected_minimum - variable_charged) + max(
            Decimal("0"), expected_fixed - fixed_charged
        )
        if adjustment > 0:
            last_item = max(items, key=lambda item: item.reference_date)
            last_item.adjustment_amount = adjustment.quantize(QUANTUM)
            last_item.accrued_amount += last_item.adjustment_amount
            last_item.save(update_fields=["adjustment_amount", "accrued_amount"])
    accrued = DailyCostAccrual.objects.filter(
        policy_id=run.policy_id,
        reference_date__gte=first,
        reference_date__lte=last,
    )
    groups: dict[tuple[UUID, UUID | None, str], Decimal] = {}
    for item in accrued:
        key = (item.provider_id, item.account_id, item.currency)
        groups[key] = groups.get(key, Decimal("0")) + item.accrued_amount
    for (provider_id, account_id, currency), amount in groups.items():
        amount = amount.quantize(QUANTUM)
        if amount <= 0:
            continue
        payment_account = cost_payment_account_id(run.policy_id, currency)
        if payment_account is None:
            raise DomainError(
                f"Configure a conta pagadora de custos em {currency}.",
                code="cost_payment_account_missing",
            )
        payable, created = CostPayable.objects.get_or_create(
            policy_id=run.policy_id,
            provider_id=provider_id,
            account_id=account_id,
            currency=currency,
            competence_start=first,
            defaults={
                "competence_end": last,
                "payment_account_id": payment_account,
                "amount": amount,
            },
        )
        if not created:
            if payable.paid_amount > 0 or payable.paid_at is not None:
                raise DomainError(
                    "A competência de custos já possui pagamento e não pode ser substituída.",
                    code="paid_cost_period_locked",
                )
            payable.competence_end = last
            payable.payment_account_id = payment_account
            payable.amount = amount
            payable.save(
                update_fields=["competence_end", "payment_account", "amount", "updated_at"]
            )
    return True


def _cost_liability(
    policy_id: UUID,
    on: date,
    *,
    consolidated: bool,
    policy_currency: str,
    exchange: _ExchangeRates,
) -> Decimal:
    open_payables = sum(
        (
            exchange.convert(
                item.amount - item.paid_amount,
                item.currency,
                policy_currency,
            )
            for item in CostPayable.objects.filter(policy_id=policy_id).only(
                "amount", "paid_amount", "currency"
            )
            if item.amount > item.paid_amount
        ),
        Decimal("0"),
    )
    if consolidated:
        return open_payables
    first = on.replace(day=1)
    current_accruals = sum(
        (
            exchange.convert(item.accrued_amount, item.currency, policy_currency)
            for item in DailyCostAccrual.objects.filter(
                policy_id=policy_id,
                reference_date__gte=first,
                reference_date__lte=on,
            ).only("accrued_amount", "currency")
        ),
        Decimal("0"),
    )
    return open_payables + current_accruals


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

    lots, obligations, event_rights, previous = _previous(run.policy_id, on)
    raw_tickets = cast(tuple[dict[str, Any], ...], ticket_effects_on(run.policy_id, on))
    payment_by_ticket = {
        item.payment_ticket_id: item
        for item in CostPayable.objects.select_for_update().filter(
            policy_id=run.policy_id,
            payment_ticket_id__in=[ticket["ticket_id"] for ticket in raw_tickets],
        )
    }
    asset_ids = {leg["asset_id"] for ticket in raw_tickets for leg in ticket["legs"]}
    asset_ids.update(item.asset_id for item in lots)
    asset_ids.update(item.asset_id for item in event_rights)
    # O universo não pode se limitar à posição atual: o direito da Data COM
    # sobrevive à venda ou transferência ocorrida antes do reconhecimento.
    events = current_asset_events()
    asset_ids.update(event.asset_id for event in events)
    asset_ids.update(
        cash_id
        for event in events
        if event.currency is not None
        for cash_id in [cash_asset_id(event.currency)]
        if cash_id is not None
    )
    assets = asset_views(asset_ids)
    prices = latest_asset_prices(
        {asset_id for asset_id in asset_ids if assets[asset_id].family != "CASH"}, on
    )
    warnings: list[str] = []
    exchange = _ExchangeRates(on, warnings)
    calculated_legs: dict[UUID, Decimal] = {}
    share_results: dict[UUID, Decimal] = {}
    share_delta = Decimal("0")
    event_effects: list[_PendingEventEffect] = []

    for ticket in raw_tickets:
        ticket_type = str(ticket["transaction_type"])
        legs = cast(tuple[dict[str, Any], ...], ticket["legs"])
        fund_ticket = any(assets[leg["asset_id"]].is_open_ended_fund for leg in legs)
        cash_leg = next((leg for leg in legs if assets[leg["asset_id"]].family == "CASH"), None)

        def resolved(
            leg: dict[str, Any],
            current_ticket_type: str = ticket_type,
            cash_leg_for_ticket: dict[str, Any] | None = cash_leg,
        ) -> Decimal:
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
                amount_currency = (
                    assets[cash_leg_for_ticket["asset_id"]].currency
                    if cash_leg_for_ticket
                    else asset.currency
                )
                converted_amount = exchange.convert(amount, amount_currency, price.currency)
                result = (converted_amount / price.price).quantize(QUANTUM)
                if current_ticket_type == "SELL":
                    result = -result
            calculated_legs[cast(UUID, leg["leg_id"])] = result
            return result

        asset_legs = [leg for leg in legs if assets[leg["asset_id"]].family != "CASH"]
        for stage in cast(tuple[str, ...], ticket["effects"]):
            applicable: list[dict[str, Any]]
            if ticket_type == "TRANSFER" and stage == "OPERATION":
                applicable = list(legs)
            elif stage == "SETTLEMENT" and ticket_type in {
                "CONTRIBUTION",
                "REDEMPTION",
                COST_PAYMENT,
            }:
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
                try:
                    _apply(
                        lots,
                        account_id=leg["account_id"],
                        asset_id=asset.id,
                        quantity=quantity,
                        on=on,
                        price=Decimal("1") if asset.family == "CASH" else unit_price,
                        cash=asset.family == "CASH",
                    )
                except DomainError as error:
                    if ticket_type != COST_PAYMENT or error.code != "position_insufficient":
                        raise
                    raise DomainError(
                        "A conta pagadora não possui caixa suficiente para quitar o custo.",
                        code="cost_payment_cash_insufficient",
                    ) from error

            ticket_id = cast(UUID, ticket["ticket_id"])
            if ticket_type in {"BUY", "SELL"} and cash_leg is not None:
                cash_quantity = resolved(cash_leg)
                if not fund_ticket and stage == "OPERATION":
                    obligations[ticket_id] = (
                        cash_leg["account_id"],
                        assets[cash_leg["asset_id"]].currency,
                        cash_quantity,
                    )
                elif not fund_ticket and stage == "SETTLEMENT":
                    obligations.pop(ticket_id, None)
                elif fund_ticket and ticket_type == "BUY" and stage == "SETTLEMENT":
                    obligations[ticket_id] = (
                        cash_leg["account_id"],
                        assets[cash_leg["asset_id"]].currency,
                        -cash_quantity,
                    )
                elif fund_ticket and ticket_type == "BUY" and stage == "QUOTATION":
                    obligations.pop(ticket_id, None)
                elif fund_ticket and ticket_type == "SELL" and stage == "QUOTATION":
                    obligations[ticket_id] = (
                        cash_leg["account_id"],
                        assets[cash_leg["asset_id"]].currency,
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

            if ticket_type == COST_PAYMENT and stage == "SETTLEMENT":
                payable = payment_by_ticket.get(ticket_id)
                if payable is None:
                    raise DomainError(
                        "A boleta de pagamento não está associada à obrigação de custo.",
                        code="cost_payment_payable_missing",
                    )
                payable.paid_amount = payable.amount
                payable.paid_at = timezone.now()
                payable.save(update_fields=["paid_amount", "paid_at", "updated_at"])

    event_effects.extend(
        _recognize_asset_events(
            on=on,
            policy_id=run.policy_id,
            policy_currency=policy.currency,
            events=events,
            lots=lots,
            prices=prices,
            rights=event_rights,
        )
    )
    event_rights, settlement_effects, _ = _settle_asset_events(
        on=on,
        events=events,
        rights=event_rights,
        lots=lots,
        warnings=warnings,
    )
    event_effects.extend(settlement_effects)

    lots = [item for item in lots if item.quantity != 0]
    nav = sum(
        (
            exchange.convert(amount, currency, policy.currency)
            for _, currency, amount in obligations.values()
        ),
        Decimal("0"),
    )
    nav += sum((right.amount for right in event_rights), Decimal("0"))
    valuations: dict[UUID, _ValuationPrice] = {}
    for lot in lots:
        asset = assets[lot.asset_id]
        valuation = valuations.setdefault(
            asset.id,
            _valuation_price(
                asset,
                prices.get(asset.id),
                policy_currency=policy.currency,
                exchange=exchange,
                on=on,
            ),
        )
        nav += lot.quantity * valuation.value

    consolidated_costs = _accrue_costs(run, on, previous, policy.currency, exchange)
    nav -= _cost_liability(
        run.policy_id,
        on,
        consolidated=consolidated_costs,
        policy_currency=policy.currency,
        exchange=exchange,
    )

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
        valuation = valuations[asset.id]
        ClosedPosition.objects.create(
            closing=closing,
            account_id=lot.account_id,
            asset_id=lot.asset_id,
            position_date=on,
            open_date=lot.open_date,
            open_price=lot.open_price,
            adjusted_open_price=lot.open_price,
            quantity=lot.quantity.quantize(QUANTUM),
            current_price=valuation.value,
            price_type=valuation.price_type,
            price_reference_date=valuation.reference_date,
        )
    for ticket_id, (account_id, currency, amount) in obligations.items():
        ClosedObligation.objects.create(
            closing=closing,
            ticket_id=ticket_id,
            account_id=account_id,
            currency=currency,
            amount=amount,
        )
    for right in event_rights:
        ClosedAssetEventRight.objects.create(
            closing=closing,
            event_id=right.event_id,
            economic_id=right.economic_id,
            account_id=right.account_id,
            asset_id=right.asset_id,
            currency=right.currency,
            recognition_date=right.recognition_date,
            expected_settlement_date=right.expected_settlement_date,
            effective_settlement_date=right.effective_settlement_date,
            eligible_quantity=right.eligible_quantity,
            amount=right.amount,
            allocations=right.allocations,
        )
    for effect in event_effects:
        AssetEventEffect.objects.create(
            closing=closing,
            event_id=effect.event_id,
            economic_id=effect.economic_id,
            account_id=effect.account_id,
            asset_id=effect.asset_id,
            stage=effect.stage,
            effect_date=on,
            currency=effect.currency,
            eligible_quantity=effect.eligible_quantity,
            amount=effect.amount,
            allocations=effect.allocations,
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
    locked = CostPayable.objects.filter(
        policy_id=run.policy_id,
        competence_end__gte=run.start_date,
    ).filter(Q(payment_ticket__isnull=False) | Q(paid_amount__gt=0) | Q(paid_at__isnull=False))
    if locked.exists():
        raise DomainError(
            "Há uma competência de custos com pagamento agendado no período solicitado.",
            code="paid_cost_period_locked",
        )
    CostPayable.objects.filter(
        policy_id=run.policy_id,
        competence_end__lt=run.start_date,
        payment_scheduled_for__gte=run.start_date,
    ).update(paid_amount=Decimal("0"), paid_at=None)
    CostPayable.objects.filter(
        policy_id=run.policy_id,
        competence_end__gte=run.start_date,
    ).delete()
    DailyCostAccrual.objects.filter(
        policy_id=run.policy_id,
        reference_date__gte=run.start_date,
    ).delete()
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
    if command.reprocessing and days[-1] != command.target_date:
        raise DomainError(
            "A data que ficará aberta precisa ser um dia útil.",
            code="reprocessing_target_not_business_day",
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
    if run.mode == ProcessingRun.Mode.REPROCESS:
        # A data-alvo é deliberadamente deixada aberta para que suas boletas possam ser
        # corrigidas. Só os úteis anteriores são reconstruídos nesta execução.
        days = days[:-1]
    run.status = ProcessingRun.Status.RUNNING
    run.save(update_fields=["status"])
    day = run.start_date
    try:
        if run.mode == ProcessingRun.Mode.REPROCESS:
            _rewind_reprocessing(run)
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
