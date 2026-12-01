"""Regras puras da tabela de custo. Sem Django, sem banco.

Como o prestador cobra: mínimo (piso do variável), fixo por período e variável em % ao ano,
com convenção linear (juro simples) ou exponencial (composto), base de 252 dias por padrão,
provisão diária ou mensal e cobrança mensal, proporcional nos meses de abertura e encerramento.
Tabela nunca muda depois de gravada: custo novo = versão nova, com início depois da anterior.
O cálculo da provisão é de outra entrega; aqui só a regra do cadastro.
"""

from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from enum import StrEnum

from maud.shared.errors import DomainError

AMOUNT_PLACES = 2
RATE_PLACES = 6
MAX_RATE_PCT = Decimal("100")
DAY_COUNT_BASES = (252, 360, 365)
LAST_DAY = 31
DEFAULT_DAY_COUNT = 252


class RateConvention(StrEnum):
    LINEAR = "LINEAR"
    EXPONENTIAL = "EXPONENTIAL"


class CalculationBase(StrEnum):
    MARKET_VALUE = "MARKET_VALUE"
    NET_ASSETS = "NET_ASSETS"
    PERIOD_AVERAGE = "PERIOD_AVERAGE"


class AccrualFrequency(StrEnum):
    DAILY = "DAILY"
    MONTHLY = "MONTHLY"


class Period(StrEnum):
    MONTHLY = "MONTHLY"
    QUARTERLY = "QUARTERLY"
    ANNUAL = "ANNUAL"


@dataclass(frozen=True)
class FeeTerms:
    minimum_amount: Decimal | None = None
    fixed_amount: Decimal | None = None
    fixed_period: str = Period.MONTHLY.value
    variable_rate_pct: Decimal | None = None
    rate_convention: str = RateConvention.LINEAR.value
    day_count_basis: int = DEFAULT_DAY_COUNT
    calculation_base: str = CalculationBase.MARKET_VALUE.value
    accrual_frequency: str = AccrualFrequency.DAILY.value
    billing_frequency: str = Period.MONTHLY.value
    prorate_partial_periods: bool = True
    # Provisão mensal: em que dia do mês (1 a 31; mês mais curto usa o último dia). Diária: vazio.
    accrual_day_of_month: int | None = None


def _places(value: Decimal) -> int | None:
    exponent = value.as_tuple().exponent
    return max(0, -exponent) if isinstance(exponent, int) else None


def _fits(value: Decimal, places: int) -> bool:
    found = _places(value)
    return found is not None and found <= places


def validate_fee_terms(terms: FeeTerms) -> FeeTerms:
    if (
        terms.minimum_amount is None
        and terms.fixed_amount is None
        and terms.variable_rate_pct is None
    ):
        raise DomainError(
            "Informe pelo menos um custo: mínimo, fixo ou variável.", code="fee_schedule_empty"
        )
    for amount in (terms.minimum_amount, terms.fixed_amount):
        if amount is not None and (amount < 0 or not _fits(amount, AMOUNT_PLACES)):
            raise DomainError(
                "Valores de custo: zero ou mais, até 2 casas decimais.", code="fee_amount_invalid"
            )
    rate = terms.variable_rate_pct
    if rate is not None and (rate < 0 or rate >= MAX_RATE_PCT or not _fits(rate, RATE_PLACES)):
        raise DomainError(
            "Taxa variável: % ao ano, de 0 a 100, até 6 casas decimais.", code="fee_rate_invalid"
        )
    if terms.minimum_amount is not None and rate is None:
        raise DomainError(
            "O mínimo é o piso do custo variável: informe a taxa variável.",
            code="fee_minimum_requires_variable",
        )
    if terms.day_count_basis not in DAY_COUNT_BASES:
        raise DomainError("Base de dias: 252, 360 ou 365.", code="fee_day_count_invalid")
    options: dict[str, type[StrEnum]] = {
        "fixed_period": Period,
        "rate_convention": RateConvention,
        "calculation_base": CalculationBase,
        "accrual_frequency": AccrualFrequency,
        "billing_frequency": Period,
    }
    for name, enum in options.items():
        if getattr(terms, name) not in enum.__members__:
            raise DomainError(
                f"Opção desconhecida em {name}: {getattr(terms, name)}.", code="fee_option_unknown"
            )
    if terms.accrual_frequency == AccrualFrequency.MONTHLY:
        day = terms.accrual_day_of_month
        if day is None or not 1 <= day <= LAST_DAY:
            raise DomainError(
                "Provisão mensal: diga o dia do mês (1 a 31; mês mais curto usa o último dia).",
                code="fee_accrual_day_invalid",
            )
        return terms
    return replace(terms, accrual_day_of_month=None)


def check_effective_date(effective_from: date, previous_from: date | None) -> None:
    if previous_from is not None and effective_from <= previous_from:
        raise DomainError(
            "A versão nova do custo tem de começar depois da anterior "
            f"({previous_from.isoformat()}).",
            code="fee_effective_date_not_after_previous",
        )


def check_reason(version: int, reason: str) -> str:
    clean = reason.strip()
    if version > 1 and not clean:
        raise DomainError("Diga o motivo da mudança de custo.", code="fee_reason_required")
    return clean
