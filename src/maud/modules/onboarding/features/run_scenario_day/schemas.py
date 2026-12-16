"""Formato do roteiro de um teste de processamento (`local-test/scenario.json`).

Aportes e resgates nascem no passivo (que lê o mesmo arquivo); aqui eles só são conferidos.
Compras e vendas são lançadas na gestão. Ativo: o identificador `INTERNAL` do cadastro.
"""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ScenarioModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CapitalMovementStep(ScenarioModel):
    date: date
    type: Literal["CONTRIBUTION", "REDEMPTION"]
    amount: Decimal = Field(gt=0)


class TradeStep(ScenarioModel):
    date: date
    side: Literal["BUY", "SELL"]
    asset: str
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(gt=0)


class ScenarioFile(ScenarioModel):
    product_code: str
    account: str = Field(description="Número da conta no custodiante (`external_id`).")
    currency: str
    start_date: date
    end_date: date
    capital_movements: list[CapitalMovementStep] = Field(default_factory=list)
    trades: list[TradeStep] = Field(default_factory=list)
