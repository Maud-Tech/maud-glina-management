"""Rentabilidade de EXEMPLO para o painel, só em desenvolvimento (`PANEL_DEMO_RETURNS`).

Não há fechamento ainda, então não há retorno de verdade. Isto existe só para enxergar o desenho
da rentabilidade com volume. Fica na casca (`web`), longe dos módulos: nada daqui chega à API, às
regras ou ao banco. Cada apólice tem sempre a mesma série (semente = id da apólice).
Quando existir fechamento, o painel lê o retorno conferido e este arquivo sai.
"""

import random
from dataclasses import dataclass
from decimal import Decimal
from statistics import median
from uuid import UUID

SOFR_EXAMPLE_PCT = Decimal("4.30")  # % a.a., valor fixo só do exemplo
MONTHS = 12
HUNDRED = Decimal(100)


@dataclass(frozen=True)
class ReturnSeries:
    """Retorno mensal em %, do mês mais antigo ao mais recente."""

    monthly: tuple[Decimal, ...]
    target_monthly: tuple[Decimal, ...]

    @property
    def last_month(self) -> Decimal:
        return self.monthly[-1]

    @property
    def cumulative(self) -> tuple[Decimal, ...]:
        return accumulate(self.monthly)

    @property
    def target_cumulative(self) -> tuple[Decimal, ...]:
        return accumulate(self.target_monthly)


def accumulate(monthly: tuple[Decimal, ...]) -> tuple[Decimal, ...]:
    """Retorno acumulado (composto) mês a mês, em %."""
    factor, out = Decimal(1), []
    for value in monthly:
        factor *= 1 + value / HUNDRED
        out.append((factor - 1) * HUNDRED)
    return tuple(out)


def noise(rng: random.Random) -> Decimal:
    """Oscilação do mês, perto de uma normal (soma de 3 sorteios), desvio de ~0,32 p.p."""
    return Decimal(sum(rng.randint(-100, 100) for _ in range(3))) / 312


def series_for(policy_id: UUID, spread_pct: Decimal | None) -> ReturnSeries:
    target_month = (SOFR_EXAMPLE_PCT + (spread_pct or Decimal(0))) / 12
    rng = random.Random(policy_id.int)
    # Sem float (regra do projeto): sorteios inteiros viram Decimal.
    skill = Decimal(rng.randint(-1200, 1000)) / 10000  # -0,12 a +0,10 p.p. ao mês
    monthly = tuple(
        (target_month + skill + noise(rng)).quantize(Decimal("0.0001")) for _ in range(MONTHS)
    )
    return ReturnSeries(monthly=monthly, target_monthly=(target_month,) * MONTHS)


@dataclass(frozen=True)
class PortfolioReturns:
    """O que o cartão mostra: mediana das apólices, a meta mediana e quantas batem a meta."""

    monthly: tuple[Decimal, ...]
    target_monthly: tuple[Decimal, ...]
    cumulative: tuple[Decimal, ...]
    target_cumulative: tuple[Decimal, ...]
    last_month: Decimal
    target_last_month: Decimal
    above_target: int
    policies: int
    by_policy: dict[UUID, ReturnSeries]


def portfolio(targets: dict[UUID, Decimal | None]) -> PortfolioReturns | None:
    if not targets:
        return None
    by_policy = {policy_id: series_for(policy_id, spread) for policy_id, spread in targets.items()}
    series = list(by_policy.values())
    cumulative = tuple(
        Decimal(median(s.cumulative[month] for s in series)) for month in range(MONTHS)
    )
    target_cumulative = tuple(
        Decimal(median(s.target_cumulative[month] for s in series)) for month in range(MONTHS)
    )
    return PortfolioReturns(
        monthly=tuple(Decimal(median(s.monthly[month] for s in series)) for month in range(MONTHS)),
        target_monthly=tuple(
            Decimal(median(s.target_monthly[month] for s in series)) for month in range(MONTHS)
        ),
        cumulative=cumulative,
        target_cumulative=target_cumulative,
        last_month=Decimal(median(s.last_month for s in series)),
        target_last_month=Decimal(median(s.target_monthly[-1] for s in series)),
        above_target=sum(1 for s in series if s.cumulative[-1] >= s.target_cumulative[-1]),
        policies=len(series),
        by_policy=by_policy,
    )
