"""Monta a conferência real das entradas antes do futuro motor econômico."""

from dataclasses import dataclass
from datetime import date
from typing import Any, cast
from uuid import UUID

from maud.modules.accounts.api import policy_account_options
from maud.modules.assets.api import asset_views, latest_asset_prices
from maud.modules.products.api import policy_view
from maud.modules.transactions.api import processing_state, ticket_effects_on
from maud.shared.errors import NotFoundError


@dataclass(frozen=True)
class ProcessingEffect:
    stage: str
    ticket_type: str
    asset_name: str
    account_name: str
    situation: str


@dataclass(frozen=True)
class PriceCheck:
    asset_name: str
    reference_date: date | None
    price_type: str
    status: str
    message: str


@dataclass(frozen=True)
class DailyProcessingPreview:
    policy_id: UUID
    processing_date: date | None
    status: str
    effects: tuple[ProcessingEffect, ...]
    prices: tuple[PriceCheck, ...]
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def operation_count(self) -> int:
        return sum(item.stage == "OPERATION" for item in self.effects)

    @property
    def quotation_count(self) -> int:
        return sum(item.stage == "QUOTATION" for item in self.effects)

    @property
    def settlement_count(self) -> int:
        return sum(item.stage == "SETTLEMENT" for item in self.effects)


@dataclass(frozen=True)
class PreviewDailyProcessingQuery:
    policy_id: UUID


def execute(query: PreviewDailyProcessingQuery) -> DailyProcessingPreview:
    policy = policy_view(query.policy_id)
    if policy is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")
    state = processing_state(query.policy_id)
    if state is None:
        return DailyProcessingPreview(query.policy_id, None, "NOT_STARTED", (), (), (), ())

    raw_effects = cast(
        tuple[dict[str, Any], ...], ticket_effects_on(query.policy_id, state.processing_date)
    )
    asset_ids = {leg["asset_id"] for ticket in raw_effects for leg in ticket["legs"]}
    assets = asset_views(asset_ids)
    accounts = {item.id: item.external_id for item in policy_account_options(query.policy_id)}
    prices = latest_asset_prices(
        {asset_id for asset_id in asset_ids if assets[asset_id].family != "CASH"},
        state.processing_date,
    )
    effects: list[ProcessingEffect] = []
    exact_price_assets: set[UUID] = set()
    for ticket in raw_effects:
        stages = ticket["effects"]
        for stage in stages:
            for leg in ticket["legs"]:
                asset_id = leg["asset_id"]
                asset = assets[asset_id]
                if stage == "QUOTATION" and asset.family != "CASH":
                    exact_price_assets.add(asset_id)
                effects.append(
                    ProcessingEffect(
                        stage=str(stage),
                        ticket_type=str(ticket["transaction_type"]),
                        asset_name=asset.short_name,
                        account_name=accounts.get(leg["account_id"], str(leg["account_id"])),
                        situation="Pronto"
                        if leg["quantity"] is not None
                        else "Calculado no processamento",
                    )
                )

    blockers: list[str] = []
    warnings: list[str] = []
    price_checks: list[PriceCheck] = []
    for asset_id in sorted(
        (item for item in asset_ids if assets[item].family != "CASH"),
        key=lambda item: assets[item].short_name,
    ):
        asset = assets[asset_id]
        price = prices.get(asset_id)
        if price is None:
            message = f"{asset.short_name}: nenhum preço positivo encontrado."
            blockers.append(message)
            price_checks.append(PriceCheck(asset.short_name, None, "", "BLOCKER", message))
            continue
        if asset_id in exact_price_assets and price.price_date != state.processing_date:
            message = f"{asset.short_name}: a cotização exige preço na data exata."
            blockers.append(message)
            price_checks.append(
                PriceCheck(asset.short_name, price.price_date, price.price_type, "BLOCKER", message)
            )
            continue
        age = (state.processing_date - price.price_date).days
        if age > 0:
            message = f"{asset.short_name}: usando preço de {price.price_date:%d/%m/%Y}."
            warnings.append(message)
            price_checks.append(
                PriceCheck(asset.short_name, price.price_date, price.price_type, "WARNING", message)
            )
        else:
            price_checks.append(
                PriceCheck(
                    asset.short_name,
                    price.price_date,
                    price.price_type,
                    "READY",
                    "Preço disponível",
                )
            )
    return DailyProcessingPreview(
        query.policy_id,
        state.processing_date,
        state.status,
        tuple(effects),
        tuple(price_checks),
        tuple(blockers),
        tuple(warnings),
    )
