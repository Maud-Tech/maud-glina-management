from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from maud.modules.accounts.api import policy_account_options
from maud.modules.assets.api import asset_views, latest_exchange_rates
from maud.modules.positions.features.list_policy_positions.schemas import (
    AssetIdentifierItem,
    PolicyClosingItem,
    PolicyObligationItem,
    PolicyPositionItem,
    PolicyPositionsResponse,
    PolicyPositionTotals,
    PositionAssetItem,
)
from maud.modules.positions.models import ClosedPosition, DailyClosing
from maud.modules.products.api import policy_view_by_product_code
from maud.shared.errors import NotFoundError

QUANTUM = Decimal("0.000000000001")


@dataclass(frozen=True)
class ListPolicyPositionsQuery:
    product_code: str
    at_date: date


def execute(query: ListPolicyPositionsQuery) -> PolicyPositionsResponse:
    policy = policy_view_by_product_code(query.product_code)
    if policy is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")

    accounts = {item.id: item for item in policy_account_options(policy.id)}
    positions = list(
        ClosedPosition.objects.filter(
            account_id__in=accounts, position_date=query.at_date
        ).order_by("account_id", "asset_id", "open_date", "open_price", "id")
    )
    closing = (
        DailyClosing.objects.filter(policy_id=policy.id, closing_date=query.at_date)
        .prefetch_related("obligations", "asset_event_rights")
        .first()
    )
    assets = asset_views({position.asset_id for position in positions})
    items: list[PolicyPositionItem] = []
    invested = Decimal("0")
    cash = Decimal("0")
    for position in positions:
        asset = assets[position.asset_id]
        account = accounts[position.account_id]
        market_value = (
            (position.quantity * position.current_price).quantize(QUANTUM)
            if position.current_price is not None
            else None
        )
        if market_value is not None:
            if asset.family == "CASH":
                cash += market_value
            else:
                invested += market_value
        items.append(
            PolicyPositionItem(
                position_id=position.id,
                account_id=position.account_id,
                account_external_id=account.external_id,
                custodian_name=account.custodian_name,
                asset=PositionAssetItem(
                    asset_id=asset.id,
                    name=asset.name,
                    short_name=asset.short_name,
                    family=asset.family,
                    currency=asset.currency,
                    identifiers=[
                        AssetIdentifierItem(
                            type=identifier.type,
                            value=identifier.value,
                            is_primary=identifier.is_primary,
                        )
                        for identifier in asset.identifiers
                    ],
                ),
                open_date=position.open_date,
                adjusted_open_price=position.adjusted_open_price,
                quantity=position.quantity,
                open_price=position.open_price,
                current_price=position.current_price,
                price_type=position.price_type,
                price_reference_date=position.price_reference_date,
                income_tax=position.income_tax,
                position_factor=position.position_factor,
                market_value=market_value,
                observation=position.observation,
            )
        )
    obligation_items: list[PolicyObligationItem] = []
    receivable = Decimal("0")
    payable = Decimal("0")
    obligations = list(closing.obligations.all()) if closing is not None else []
    event_rights = list(closing.asset_event_rights.all()) if closing is not None else []
    pairs = {
        (obligation.currency, policy.currency)
        for obligation in obligations
        if obligation.currency != policy.currency
    }
    pairs.update(
        (right.currency, policy.currency)
        for right in event_rights
        if right.currency != policy.currency
    )
    rates = latest_exchange_rates(pairs, query.at_date)
    for obligation in obligations:
        account = accounts[obligation.account_id]
        nature = "RECEIVABLE" if obligation.amount > 0 else "PAYABLE"
        converted = obligation.amount
        if obligation.currency != policy.currency:
            rate = rates.get((obligation.currency, policy.currency))
            if rate is None:
                raise NotFoundError(
                    "Taxa usada no fechamento não está mais disponível.",
                    code="exchange_rate_not_available",
                )
            converted *= rate.rate
        if obligation.amount > 0:
            receivable += converted
        else:
            payable += -converted
        obligation_items.append(
            PolicyObligationItem(
                ticket_id=obligation.ticket_id,
                account_id=obligation.account_id,
                account_external_id=account.external_id,
                custodian_name=account.custodian_name,
                currency=obligation.currency,
                amount=obligation.amount,
                nature=nature,
            )
        )
    for right in event_rights:
        account = accounts[right.account_id]
        converted = right.amount
        if right.currency != policy.currency:
            rate = rates.get((right.currency, policy.currency))
            if rate is None:
                raise NotFoundError(
                    "Taxa usada no fechamento não está mais disponível.",
                    code="exchange_rate_not_available",
                )
            converted *= rate.rate
        receivable += converted
        obligation_items.append(
            PolicyObligationItem(
                event_id=right.event_id,
                source_type="ASSET_EVENT",
                account_id=right.account_id,
                account_external_id=account.external_id,
                custodian_name=account.custodian_name,
                currency=right.currency,
                amount=right.amount,
                nature="RECEIVABLE",
                asset_id=right.asset_id,
                recognition_date=right.recognition_date,
                eligible_quantity=right.eligible_quantity,
            )
        )
    return PolicyPositionsResponse(
        policy_id=policy.id,
        policy_number=policy.policy_number,
        product_code=policy.product_code,
        currency=policy.currency,
        position_date=query.at_date,
        closing=(
            PolicyClosingItem(
                status=closing.status,
                net_asset_value=closing.net_asset_value,
                share_quantity=closing.share_quantity,
                unit_price=closing.unit_price,
                warnings=list(closing.warnings),
            )
            if closing is not None
            else None
        ),
        totals=PolicyPositionTotals(
            invested_value=invested.quantize(QUANTUM),
            cash_value=cash.quantize(QUANTUM),
            receivable_value=receivable.quantize(QUANTUM),
            payable_value=payable.quantize(QUANTUM),
        ),
        positions=items,
        obligations=obligation_items,
    )
