"""Fachada pública do módulo assets.

Funções aqui recebem e devolvem tipos simples (nunca models do ORM).
Mudar uma assinatura deste arquivo é mudança de contrato entre frentes: combine antes.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from django.db.models import Case, IntegerField, Q, Value, When

from maud.modules.assets.features.ensure_asset.handler import (
    AssetData,
    EnsuredAsset,
    EnsuredPrices,
    EventData,
    PriceData,
    ensure_asset,
    ensure_event,
    ensure_prices,
)
from maud.modules.assets.features.import_asset_prices.handler import PriceImportError
from maud.modules.assets.features.record_market_prices.handler import (
    MarketPrice,
    RecordedPrices,
)
from maud.modules.assets.features.record_market_prices.handler import (
    execute as record_market_prices,
)
from maud.modules.assets.models import (
    Asset,
    AssetClassification,
    AssetEvent,
    AssetIdentifier,
    AssetPrice,
    CashAsset,
    Fund,
)

__all__ = [
    "AssetData",
    "EnsuredAsset",
    "EnsuredPrices",
    "EventData",
    "MarketPrice",
    "PriceData",
    "PriceImportError",
    "RecordedPrices",
    "ensure_asset",
    "ensure_event",
    "ensure_prices",
    "record_market_prices",
]


@dataclass(frozen=True)
class AssetIdentifierView:
    type: str
    value: str
    is_primary: bool


@dataclass(frozen=True)
class AssetView:
    id: UUID
    name: str
    short_name: str
    family: str
    currency: str
    is_open_ended_fund: bool
    identifiers: tuple[AssetIdentifierView, ...]
    primary_ticker: str | None
    maturity_date: date | None


@dataclass(frozen=True)
class AssetPriceView:
    asset_id: UUID
    price: Decimal
    price_date: date
    price_type: str
    currency: str


@dataclass(frozen=True)
class ExchangeRateView:
    source_currency: str
    target_currency: str
    rate: Decimal
    price_date: date
    price_type: str
    inverted: bool
    via_currency: str | None = None


@dataclass(frozen=True)
class AssetEventView:
    id: UUID
    economic_id: UUID
    version: int
    asset_id: UUID
    event_type: str
    status: str
    record_date: date
    recognition_date: date | None
    expected_settlement_date: date | None
    effective_settlement_date: date | None
    legacy_settlement_date: date | None
    gross_amount_per_unit: Decimal | None
    percentage_rate: Decimal | None
    currency: str | None
    currency_decimal_places: int | None
    canceled: bool


EXCHANGE_BRIDGE_CURRENCY = "BRL"


def asset_options() -> tuple[AssetView, ...]:
    """Ativos ativos, ordenados para seletores operacionais de outros módulos."""
    asset_ids = set(Asset.objects.filter(status=Asset.Status.ACTIVE).values_list("id", flat=True))
    views = asset_views(asset_ids)
    return tuple(sorted(views.values(), key=lambda item: (item.short_name, item.name)))


def search_asset_options(query: str, *, limit: int = 20) -> tuple[AssetView, ...]:
    """Busca operacional por nome, código, ticker ou identificador externo."""
    assets = Asset.objects.filter(status=Asset.Status.ACTIVE)
    normalized = query.strip()
    if normalized:
        assets = assets.filter(
            Q(name__icontains=normalized)
            | Q(short_name__icontains=normalized)
            | Q(listings__ticker__icontains=normalized, listings__active=True)
            | Q(identifiers__value__icontains=normalized)
        ).distinct()
    asset_ids = set(
        assets.order_by("short_name", "name").values_list("id", flat=True)[: max(1, limit)]
    )
    views = asset_views(asset_ids)
    return tuple(sorted(views.values(), key=lambda item: (item.short_name, item.name)))


def asset_views(asset_ids: set[UUID]) -> dict[UUID, AssetView]:
    """Cadastros dos ativos pedidos, indexados por ID e sem expor ORM."""
    assets = (
        Asset.objects.filter(id__in=asset_ids)
        .select_related("debt_details")
        .prefetch_related("identifiers", "listings")
    )
    open_ended_fund_ids = set(
        Fund.objects.filter(asset_id__in=asset_ids, open_ended=True).values_list(
            "asset_id", flat=True
        )
    )
    result: dict[UUID, AssetView] = {}
    for asset in assets:
        listings = sorted(
            (item for item in asset.listings.all() if item.active),
            key=lambda item: (not item.is_primary, item.ticker),
        )
        debt = getattr(asset, "debt_details", None)
        result[asset.id] = AssetView(
            id=asset.id,
            name=asset.name,
            short_name=asset.short_name,
            family=asset.asset_family,
            currency=asset.currency_id,
            is_open_ended_fund=asset.id in open_ended_fund_ids,
            identifiers=tuple(
                AssetIdentifierView(
                    type=identifier.identifier_type,
                    value=identifier.value,
                    is_primary=identifier.is_primary,
                )
                for identifier in sorted(
                    asset.identifiers.all(), key=lambda item: (item.identifier_type, item.value)
                )
            ),
            primary_ticker=listings[0].ticker if listings else None,
            maturity_date=debt.maturity_date if debt is not None else None,
        )
    return result


def asset_class_codes() -> frozenset[str]:
    """Códigos das classes de ativo (ex.: EQUITY, FIXED_INCOME), para regras de outros módulos."""
    return frozenset(AssetClassification.AssetClass.values)


def asset_class_choices() -> tuple[tuple[str, str], ...]:
    """Classes de ativo com o rótulo das telas (ex.: ("EQUITY", "Renda variável")), na ordem."""
    return tuple((str(code), str(label)) for code, label in AssetClassification.AssetClass.choices)


def latest_asset_prices(asset_ids: set[UUID], on: date) -> dict[UUID, AssetPriceView]:
    """Último preço positivo até a data, preferindo MKT, MD e CURVE na mesma data."""
    prices = (
        AssetPrice.objects.filter(asset_id__in=asset_ids, price_date__lte=on, price__gt=0)
        .annotate(
            type_priority=Case(
                When(price_type=AssetPrice.Type.MKT, then=Value(1)),
                When(price_type=AssetPrice.Type.MD, then=Value(2)),
                default=Value(3),
                output_field=IntegerField(),
            )
        )
        .order_by("asset_id", "-price_date", "type_priority", "id")
    )
    selected: dict[UUID, AssetPriceView] = {}
    for price in prices:
        if price.asset_id not in selected:
            selected[price.asset_id] = AssetPriceView(
                asset_id=price.asset_id,
                price=price.price,
                price_date=price.price_date,
                price_type=price.price_type,
                currency=price.currency_id,
            )
    return selected


def current_asset_events(asset_ids: set[UUID] | None = None) -> tuple[AssetEventView, ...]:
    """Última revisão de cada evento; sem filtro preserva direitos após a venda."""
    rows = AssetEvent.objects.all()
    if asset_ids is not None:
        rows = rows.filter(asset_id__in=asset_ids)
    rows = rows.select_related("currency").order_by("economic_id", "-version", "-created_at", "id")
    selected: dict[UUID, AssetEventView] = {}
    for event in rows:
        if event.economic_id in selected:
            continue
        selected[event.economic_id] = AssetEventView(
            id=event.id,
            economic_id=event.economic_id,
            version=event.version,
            asset_id=event.asset_id,
            event_type=event.event_type,
            status=event.event_status,
            record_date=event.event_date,
            recognition_date=event.recognition_date,
            expected_settlement_date=event.expected_settlement_date,
            effective_settlement_date=event.effective_settlement_date,
            legacy_settlement_date=event.settlement_date,
            gross_amount_per_unit=event.gross_amount_per_unit,
            percentage_rate=event.percentage_rate,
            currency=event.currency_id,
            currency_decimal_places=(event.currency.decimal_places if event.currency else None),
            canceled=event.event_status == AssetEvent.Status.CANCELED,
        )
    return tuple(selected.values())


def _direct_exchange_rates(
    pairs: set[tuple[str, str]], on: date
) -> dict[tuple[str, str], ExchangeRateView]:
    """Resolve somente taxas diretas ou inversas entre os pares pedidos."""
    selected: dict[tuple[str, str], ExchangeRateView] = {}
    for source, target in pairs:
        if source == target:
            selected[(source, target)] = ExchangeRateView(
                source, target, Decimal("1"), on, "", False
            )
    foreign_pairs = {pair for pair in pairs if pair[0] != pair[1]}
    if not foreign_pairs:
        return selected
    currencies = {currency for pair in foreign_pairs for currency in pair}
    cash_by_currency = dict(
        CashAsset.objects.filter(currency_id__in=currencies).values_list("currency_id", "asset_id")
    )
    currency_by_cash = {asset_id: currency for currency, asset_id in cash_by_currency.items()}
    relevant_cash_ids = set(currency_by_cash)
    prices = AssetPrice.objects.filter(
        asset_id__in=relevant_cash_ids,
        currency_id__in=currencies,
        price_date__lte=on,
        price__gt=0,
    ).order_by("-price_date", "id")
    priority: dict[str, int] = {
        AssetPrice.Type.MKT: 3,
        AssetPrice.Type.MD: 2,
        AssetPrice.Type.CURVE: 1,
    }
    scores: dict[tuple[str, str], tuple[date, int, int]] = {}
    for price in prices:
        asset_currency = currency_by_cash[price.asset_id]
        quote_currency = price.currency_id
        candidates = (
            ((asset_currency, quote_currency), price.price, False),
            ((quote_currency, asset_currency), Decimal("1") / price.price, True),
        )
        for pair, rate, inverted in candidates:
            if pair not in foreign_pairs:
                continue
            score = (price.price_date, priority.get(price.price_type, 0), int(not inverted))
            if pair in scores and scores[pair] >= score:
                continue
            scores[pair] = score
            selected[pair] = ExchangeRateView(
                pair[0], pair[1], rate, price.price_date, price.price_type, inverted
            )
    return selected


def latest_exchange_rates(
    pairs: set[tuple[str, str]], on: date
) -> dict[tuple[str, str], ExchangeRateView]:
    """Resolve taxas diretas, inversas ou cruzadas exclusivamente via BRL."""
    selected = _direct_exchange_rates(pairs, on)
    unresolved = {
        pair
        for pair in pairs
        if pair not in selected
        and pair[0] != EXCHANGE_BRIDGE_CURRENCY
        and pair[1] != EXCHANGE_BRIDGE_CURRENCY
    }
    if not unresolved:
        return selected

    bridge_pairs = {
        (currency, EXCHANGE_BRIDGE_CURRENCY)
        for pair in unresolved
        for currency in pair
        if currency != EXCHANGE_BRIDGE_CURRENCY
    }
    bridge_rates = _direct_exchange_rates(bridge_pairs, on)
    priority: dict[str, int] = {
        AssetPrice.Type.MKT: 3,
        AssetPrice.Type.MD: 2,
        AssetPrice.Type.CURVE: 1,
    }
    for source, target in unresolved:
        source_rate = bridge_rates.get((source, EXCHANGE_BRIDGE_CURRENCY))
        target_rate = bridge_rates.get((target, EXCHANGE_BRIDGE_CURRENCY))
        if source_rate is None or target_rate is None:
            continue
        price_type = min(
            (source_rate.price_type, target_rate.price_type),
            key=lambda item: priority.get(item, 0),
        )
        selected[(source, target)] = ExchangeRateView(
            source_currency=source,
            target_currency=target,
            rate=source_rate.rate / target_rate.rate,
            price_date=min(source_rate.price_date, target_rate.price_date),
            price_type=price_type,
            inverted=False,
            via_currency=EXCHANGE_BRIDGE_CURRENCY,
        )
    return selected


def cash_asset_id(currency: str) -> UUID | None:
    """Ativo de caixa cadastrado para a moeda, sem expor o ORM."""
    return CashAsset.objects.filter(currency_id=currency).values_list("asset_id", flat=True).first()


def asset_id_by_identifier(identifier_type: str, value: str) -> UUID | None:
    """O ativo dono do identificador (tipo + valor), se existe."""
    return (
        AssetIdentifier.objects.filter(identifier_type=identifier_type, value=value)
        .values_list("asset_id", flat=True)
        .first()
    )
