"""Termos e limites do regulamento como chegam pela API (ADR 0013).

Mesmos campos da tela (`MandateTerms`, `LimitTerms`). Percentual e valor: decimal como texto.
Também usados pela criação completa (`onboarding`), pela fachada `products.api`.
"""

from decimal import Decimal

from ninja import Schema
from pydantic import Field

from maud.modules.products.domain.mandate import (
    LimitDimension,
    LimitTerms,
    MandateTerms,
    ReturnBenchmark,
)


class MandateTermsRequest(Schema):
    risk_level: int | None = None
    target_return_benchmark: ReturnBenchmark = ReturnBenchmark.SOFR
    target_return_spread_pct: Decimal | None = None
    liquidity_days: int | None = None
    max_average_term_years: Decimal | None = None
    eligible_asset_classes: list[str] = Field(default_factory=list)
    min_initial_amount: Decimal | None = None
    min_additional_amount: Decimal | None = None
    subscription_settlement_days: int | None = None
    min_redemption_amount: Decimal | None = None
    min_balance_amount: Decimal | None = None
    redemption_notice_days: int | None = None
    redemption_settlement_days: int | None = None
    lock_up_months: int | None = None
    notes: str = ""

    def to_terms(self) -> MandateTerms:
        data = self.model_dump()
        data["eligible_asset_classes"] = tuple(self.eligible_asset_classes)
        return MandateTerms(**data)


class ExposureLimitRequest(Schema):
    dimension: LimitDimension
    target: str = Field(default="", description="Vazio para SINGLE_ASSET.")
    min_pct: Decimal
    max_pct: Decimal

    def to_terms(self) -> LimitTerms:
        return LimitTerms(
            dimension=self.dimension, target=self.target, min_pct=self.min_pct, max_pct=self.max_pct
        )


class UpdateMandateDraftRequest(Schema):
    terms: MandateTermsRequest
    limits: list[ExposureLimitRequest] = Field(default_factory=list)
    reason: str = ""
