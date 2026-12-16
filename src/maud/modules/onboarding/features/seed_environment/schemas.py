"""Formato do arquivo do cadastro básico de um ambiente (`seed_environment`).

O mesmo formato serve para o teste local e para produção; muda só o conteúdo. Referência a
empresa do próprio arquivo: `"@chave"` (ex.: `"insurer_entity_id": "@insurer"`).
"""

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


class PolicyAccountSeed(SeedModel):
    currency: str
    account: str = Field(description="Número da conta no custodiante (`external_id`).")


class ProductSeed(SeedModel):
    setup: dict[str, Any] = Field(
        description='Corpo de POST /api/v1/product-setups, com "@chave" no lugar dos ids.'
    )
    capital_movement_accounts: list[PolicyAccountSeed] = Field(default_factory=list)
    cost_payment_accounts: list[PolicyAccountSeed] = Field(default_factory=list)


class SeedFile(SeedModel):
    currencies: list[CurrencySeed] = Field(default_factory=list)
    countries: list[CountrySeed] = Field(default_factory=list)
    companies: list[CompanySeed] = Field(default_factory=list)
    products: list[ProductSeed] = Field(default_factory=list)
