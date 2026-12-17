"""Formato do arquivo do cadastro básico de um ambiente (`seed_environment`).

O mesmo formato serve para o teste local e para produção; muda só o conteúdo. Referência a
empresa do próprio arquivo: `"@chave"` (ex.: `"insurer_entity_id": "@insurer"`).
"""

from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SeedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CurrencySeed(SeedModel):
    code: str
    name: str
    symbol: str


class CountrySeed(SeedModel):
    code: str
    name: str
    currency: str


class CompanySeed(SeedModel):
    key: str = Field(description='Apelido usado nas referências "@chave" do arquivo.')
    display_name: str
    legal_name: str
    registration_country: str
    registration_number: str
    trading_name: str = ""
    incorporation_country: str = ""
    sector: str = ""
    roles: list[str] = Field(default_factory=list, description="Papéis de prestador.")


class PriceSeed(SeedModel):
    date: date
    price: Decimal
    type: str = "MKT"


class EventSeed(SeedModel):
    """Evento de renda já pago (ver `docs/asset-events.md`)."""

    type: str = Field(description="Tipo do evento (ex.: DIVIDEND).")
    event_date: date = Field(description="Data COM.")
    effective_settlement_date: date = Field(description="Dia em que o dinheiro entrou.")
    gross_amount_per_unit: Decimal = Field(gt=0, description="Valor por unidade, moeda do ativo.")


class AssetSeed(SeedModel):
    identifier_type: str = Field(description="Tipo do identificador (ex.: INTERNAL, ISIN).")
    identifier: str = Field(description="Valor do identificador; é a chave do ativo.")
    name: str
    short_name: str
    currency: str
    market_type: str
    asset_family: str = "GENERIC"
    generic_type: str = ""
    description: str = ""
    raw_data: dict[str, Any] = Field(default_factory=dict, description="Origem do cadastro.")
    prices: list[PriceSeed] = Field(default_factory=list)
    events: list[EventSeed] = Field(default_factory=list)


class PolicyAccountSeed(SeedModel):
    currency: str
    account: str = Field(description="Número da conta no custodiante (`external_id`).")


class ServiceLinkSeed(SeedModel):
    provider_id: str = Field(description='Prestador, como "@chave".')
    role: str = Field(description="Papel na apólice (ex.: ASSET_MANAGER).")
    fee: dict[str, Any] | None = Field(
        default=None, description="Custo do prestador (corpo de POST /api/v1/fee-schedules)."
    )


class ProductSeed(SeedModel):
    setup: dict[str, Any] = Field(
        description='Corpo de POST /api/v1/product-setups, com "@chave" no lugar dos ids.'
    )
    service_links: list[ServiceLinkSeed] = Field(
        default_factory=list, description="Gestora, estruturadora e securitizadora da apólice."
    )
    capital_movement_accounts: list[PolicyAccountSeed] = Field(default_factory=list)
    cost_payment_accounts: list[PolicyAccountSeed] = Field(default_factory=list)


class SeedFile(SeedModel):
    currencies: list[CurrencySeed] = Field(default_factory=list)
    countries: list[CountrySeed] = Field(default_factory=list)
    companies: list[CompanySeed] = Field(default_factory=list)
    assets: list[AssetSeed] = Field(default_factory=list)
    products: list[ProductSeed] = Field(default_factory=list)
