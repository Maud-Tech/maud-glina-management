"""Tabela de custo como chega pela API (ADR 0013). Mesmos campos da tela (`FeeTerms`).

Também usado pela criação completa (`onboarding`), pela fachada `accounts.api`.
"""

from datetime import date
from decimal import Decimal
from uuid import UUID

from ninja import Schema
from pydantic import Field

from maud.modules.accounts.domain.fees import (
    DEFAULT_DAY_COUNT,
    AccrualFrequency,
    CalculationBase,
    FeeTerms,
    Period,
    RateConvention,
)


class FeeTermsRequest(Schema):
    effective_from: date
    minimum_amount: Decimal | None = None
    fixed_amount: Decimal | None = None
    fixed_period: str = Period.MONTHLY.value
    variable_rate_pct: Decimal | None = Field(default=None, description="% ao ano.")
    rate_convention: str = RateConvention.LINEAR.value
    day_count_basis: int = DEFAULT_DAY_COUNT
    calculation_base: str = CalculationBase.MARKET_VALUE.value
    accrual_frequency: str = AccrualFrequency.DAILY.value
    billing_frequency: str = Period.MONTHLY.value
    prorate_partial_periods: bool = True
    accrual_day_of_month: int | None = None
    reason: str = Field(default="", description="Obrigatório da versão 2 em diante.")

    def to_terms(self) -> FeeTerms:
        return FeeTerms(**self.model_dump(include=set(FeeTerms.__dataclass_fields__)))


class CreateFeeScheduleRequest(FeeTermsRequest):
    policy_id: UUID | None = Field(default=None, description="Dona: a apólice ou a conta.")
    account_id: UUID | None = None
    provider_id: UUID | None = Field(
        default=None, description="Quem cobra. Vazio: seguradora (apólice) ou custodiante (conta)."
    )
