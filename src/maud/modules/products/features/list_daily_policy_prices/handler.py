"""Preço da apólice em cada dia de um período, numa consulta só.

Mesma regra de `get_policy_price` aplicada a cada dia: vale o último preço gravado até aquele dia
(na mesma data, a maior versão); dia sem preço anterior usa o preço temporário, marcado
`is_default=true`. Serve o passivo, que calcula a posição dia a dia e antes chamava a consulta
de um dia para cada dia (até ~1.100 chamadas por pedido).

Cache (ADR 0017): o resultado fica no Redis; qualquer gravação na gestão (preço novo, apólice)
troca a geração e a próxima consulta recalcula. Erros não ficam em cache.

Erros: 400 invalid_date_range, date_range_too_large · 404 policy_not_found, price_not_available ·
422 price_currency_mismatch
"""

from dataclasses import dataclass
from datetime import date, timedelta

from django.conf import settings

from maud.modules.products.domain.policy import PolicyPriceStatus
from maud.modules.products.features.list_daily_policy_prices.schemas import (
    DailyPolicyPriceItem,
    DailyPolicyPricesResponse,
)
from maud.modules.products.models import Policy, PolicyPrice
from maud.modules.products.queries import default_policy_price
from maud.shared.cache import cached
from maud.shared.errors import DomainError, NotFoundError

MAX_DATE_RANGE_DAYS = 366


class DailyPriceRangeError(Exception):
    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True)
class ListDailyPolicyPricesQuery:
    product_code: str
    currency: str
    start_date: date
    end_date: date


def execute(query: ListDailyPolicyPricesQuery) -> DailyPolicyPricesResponse:
    # 1. Período válido (o mesmo limite da posição no passivo).
    if query.start_date > query.end_date:
        raise DailyPriceRangeError(
            "Data inicial não pode ser posterior à data final.", code="invalid_date_range"
        )
    if (query.end_date - query.start_date).days >= MAX_DATE_RANGE_DAYS:
        raise DailyPriceRangeError(
            "O período não pode ultrapassar 366 dias.", code="date_range_too_large"
        )

    # 2. Do cache, se a gestão não gravou nada desde a última vez.
    return cached(
        "products.daily_policy_prices",
        {
            "product_code": query.product_code.strip(),
            "currency": query.currency.strip().upper(),
            "start_date": query.start_date,
            "end_date": query.end_date,
            "default_enabled": settings.ENABLE_DEFAULT_POLICY_PRICE,
            "default_price": settings.DEFAULT_POLICY_PRICE,
        },
        DailyPolicyPricesResponse,
        lambda: _compute(query),
    )


def _compute(query: ListDailyPolicyPricesQuery) -> DailyPolicyPricesResponse:
    # 3. Apólice pelo código e moeda igual à dela.
    policy = (
        Policy.objects.select_related("product")
        .filter(product__code=query.product_code.strip())
        .first()
    )
    if policy is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")
    currency = query.currency.strip().upper()
    if currency != policy.currency_id:
        raise DomainError("Moeda diferente da apólice.", code="price_currency_mismatch")

    # 4. Preços que importam: o último antes do período e todos dentro dele, em ordem; na mesma
    #    data, a maior versão fica por último e vence.
    before = (
        PolicyPrice.objects.filter(policy=policy, reference_date__lt=query.start_date)
        .order_by("-reference_date", "-version")
        .first()
    )
    inside = PolicyPrice.objects.filter(
        policy=policy, reference_date__range=(query.start_date, query.end_date)
    ).order_by("reference_date", "version")
    by_date = {price.reference_date: price for price in inside}

    # 5. Dia a dia: o último preço até o dia; sem nenhum, o temporário.
    current = before
    items = []
    day = query.start_date
    while day <= query.end_date:
        current = by_date.get(day, current)
        if current is None:
            items.append(
                DailyPolicyPriceItem(
                    on=day,
                    unit_price=default_policy_price(),
                    reference_date=day,
                    version=None,
                    status=PolicyPriceStatus.PRELIMINARY,
                    is_default=True,
                )
            )
        else:
            items.append(
                DailyPolicyPriceItem(
                    on=day,
                    unit_price=current.unit_price,
                    reference_date=current.reference_date,
                    version=current.version,
                    status=PolicyPriceStatus(current.status),
                    is_default=False,
                )
            )
        day += timedelta(days=1)

    return DailyPolicyPricesResponse(
        product_code=policy.product.code,
        currency=policy.currency_id,
        start_date=query.start_date,
        end_date=query.end_date,
        prices=items,
    )
