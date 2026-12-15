"""Consulta a fotografia corrente por conta e lote, com passivos separados."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from django.db.models import Q

from maud.modules.accounts.api import policy_account_options
from maud.modules.assets.api import asset_views, latest_exchange_rates
from maud.modules.positions.models import CostPayable, DailyClosing, DailyCostAccrual
from maud.modules.products.api import policy_view
from maud.modules.providers.api import provider_names
from maud.shared.errors import NotFoundError


@dataclass(frozen=True)
class PolicyHoldingsQuery:
    policy_id: UUID
    at_date: date | None = None
    account_id: UUID | None = None
    family: str = ""


@dataclass(frozen=True)
class HoldingRow:
    account_id: UUID
    account_name: str
    custodian_name: str
    asset_name: str
    asset_short_name: str
    asset_family: str
    currency: str
    open_date: date
    quantity: Decimal
    open_price: Decimal | None
    current_price: Decimal
    market_value: Decimal
    weight: Decimal | None


@dataclass(frozen=True)
class ObligationRow:
    ticket_id: UUID | None
    account_name: str
    currency: str
    amount: Decimal
    nature: str
    source: str


@dataclass(frozen=True)
class PolicyHoldings:
    policy_id: UUID
    currency: str
    requested_date: date | None
    position_date: date | None
    net_asset_value: Decimal | None
    invested_value: Decimal
    cash_value: Decimal
    receivable_value: Decimal
    payable_value: Decimal
    rows: tuple[HoldingRow, ...]
    obligations: tuple[ObligationRow, ...]


def execute(query: PolicyHoldingsQuery) -> PolicyHoldings:
    policy = policy_view(query.policy_id)
    if policy is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")
    closings = DailyClosing.objects.filter(policy_id=query.policy_id)
    if query.at_date is not None:
        closings = closings.filter(closing_date__lte=query.at_date)
    closing = closings.order_by("-closing_date").first()
    if closing is None:
        return PolicyHoldings(
            query.policy_id,
            policy.currency,
            query.at_date,
            None,
            None,
            Decimal("0"),
            Decimal("0"),
            Decimal("0"),
            Decimal("0"),
            (),
            (),
        )
    positions = list(closing.positions.all().order_by("account_id", "asset_id", "open_date", "id"))
    if query.account_id:
        positions = [item for item in positions if item.account_id == query.account_id]
    assets = asset_views({item.asset_id for item in positions})
    accounts = {item.id: item for item in policy_account_options(query.policy_id)}
    rate_cache: dict[tuple[str, str], Decimal] = {}

    def in_policy_currency(amount: Decimal, currency: str) -> Decimal:
        if currency == policy.currency:
            return amount
        pair = (currency, policy.currency)
        if pair not in rate_cache:
            quote = latest_exchange_rates({pair}, closing.closing_date).get(pair)
            if quote is None:
                raise NotFoundError(
                    "Taxa usada no fechamento não está mais disponível.",
                    code="exchange_rate_not_available",
                )
            rate_cache[pair] = quote.rate
        return amount * rate_cache[pair]

    rows: list[HoldingRow] = []
    invested = Decimal("0")
    cash = Decimal("0")
    for position in positions:
        asset = assets[position.asset_id]
        if query.family and asset.family != query.family:
            continue
        current_price = position.current_price or Decimal("0")
        value = position.quantity * current_price
        if asset.family == "CASH":
            cash += value
        else:
            invested += value
        account = accounts[position.account_id]
        rows.append(
            HoldingRow(
                position.account_id,
                account.external_id,
                account.custodian_name,
                asset.name,
                asset.short_name,
                asset.family,
                asset.currency,
                position.open_date,
                position.quantity,
                position.open_price,
                current_price,
                value,
                value / closing.net_asset_value if closing.net_asset_value else None,
            )
        )
    obligations_source = list(closing.obligations.all().order_by("account_id", "ticket_id"))
    if query.account_id:
        obligations_source = [
            item for item in obligations_source if item.account_id == query.account_id
        ]
    if query.family:
        obligations_source = []
    obligation_rows: list[ObligationRow] = []
    receivable = Decimal("0")
    payable = Decimal("0")
    for obligation in obligations_source:
        if obligation.amount > 0:
            receivable += in_policy_currency(obligation.amount, obligation.currency)
            nature = "RECEIVABLE"
        else:
            payable += in_policy_currency(-obligation.amount, obligation.currency)
            nature = "PAYABLE"
        obligation_rows.append(
            ObligationRow(
                obligation.ticket_id,
                accounts[obligation.account_id].external_id,
                obligation.currency,
                obligation.amount,
                nature,
                f"Boleta {obligation.ticket_id}",
            )
        )
    if not query.family:
        payables = list(
            CostPayable.objects.filter(
                policy_id=query.policy_id,
                competence_end__lte=closing.closing_date,
            )
            .filter(Q(paid_at__isnull=True) | Q(paid_at__date__gt=closing.closing_date))
            .order_by("competence_start", "provider_id")
        )
        payable_keys = {
            (item.provider_id, item.account_id, item.competence_start) for item in payables
        }
        month_start = closing.closing_date.replace(day=1)
        accrued = list(
            DailyCostAccrual.objects.filter(
                policy_id=query.policy_id,
                reference_date__range=(month_start, closing.closing_date),
            ).order_by("provider_id", "account_id")
        )
        provider_ids = {item.provider_id for item in payables} | {
            item.provider_id for item in accrued
        }
        names = provider_names(list(provider_ids))
        for item in payables:
            if query.account_id and item.account_id != query.account_id:
                continue
            outstanding = item.amount - item.paid_amount
            if outstanding <= 0:
                continue
            payable += in_policy_currency(outstanding, item.currency)
            obligation_rows.append(
                ObligationRow(
                    None,
                    accounts[item.payment_account_id].external_id,
                    item.currency,
                    -outstanding,
                    "PAYABLE",
                    f"{names.get(item.provider_id, 'Prestador')} · {item.competence_start:%m/%Y}",
                )
            )
        current: dict[tuple[UUID, UUID | None, str], Decimal] = {}
        for accrual in accrued:
            if (accrual.provider_id, accrual.account_id, month_start) in payable_keys:
                continue
            key = (accrual.provider_id, accrual.account_id, accrual.currency)
            current[key] = current.get(key, Decimal("0")) + accrual.accrued_amount
        for (provider_id, account_id, currency), amount in current.items():
            if query.account_id and account_id != query.account_id:
                continue
            payable += in_policy_currency(amount, currency)
            obligation_rows.append(
                ObligationRow(
                    None,
                    accounts[account_id].external_id if account_id else "Apólice",
                    currency,
                    -amount,
                    "PAYABLE",
                    f"{names.get(provider_id, 'Prestador')} · acumulado do mês",
                )
            )
    return PolicyHoldings(
        query.policy_id,
        policy.currency,
        query.at_date,
        closing.closing_date,
        closing.net_asset_value,
        invested,
        cash,
        receivable,
        payable,
        tuple(rows),
        tuple(obligation_rows),
    )
