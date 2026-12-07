"""Listar a versão efetiva do preço da apólice em cada data de um período inclusivo.

Dias sem preço persistido são omitidos. O fallback temporário da consulta pontual não cria uma
série histórica artificial.
"""

from dataclasses import dataclass
from datetime import date

from django.db.models import OuterRef, Subquery

from maud.modules.products.domain.policy import PolicyPriceStatus
from maud.modules.products.features.list_policy_prices.schemas import (
    PolicyPriceItem,
    PolicyPricesResponse,
)
from maud.modules.products.models import Policy, PolicyPrice
from maud.shared.errors import NotFoundError

MAX_DATE_RANGE_DAYS = 366


class PolicyPriceRangeError(Exception):
    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True)
class ListPolicyPricesQuery:
    product_code: str
    start_date: date
    end_date: date


def execute(query: ListPolicyPricesQuery) -> PolicyPricesResponse:
    # 1. Valida o período público antes de consultar o banco.
    if query.start_date > query.end_date:
        raise PolicyPriceRangeError(
            "Data inicial não pode ser posterior à data final.", code="invalid_date_range"
        )
    if (query.end_date - query.start_date).days >= MAX_DATE_RANGE_DAYS:
        raise PolicyPriceRangeError(
            "O período não pode ultrapassar 366 dias.", code="date_range_too_large"
        )

    # 2. Resolve a apólice pelo código compartilhado.
    policy = (
        Policy.objects.select_related("product", "currency")
        .filter(product__code=query.product_code.strip())
        .first()
    )
    if policy is None:
        raise NotFoundError("Apólice não encontrada.", code="policy_not_found")

    # 3. Para cada data, somente a versão de maior número é efetiva.
    latest_version = (
        PolicyPrice.objects.filter(policy=policy, reference_date=OuterRef("reference_date"))
        .order_by("-version")
        .values("version")[:1]
    )
    prices = PolicyPrice.objects.filter(
        policy=policy,
        reference_date__range=(query.start_date, query.end_date),
        version=Subquery(latest_version),
    ).order_by("reference_date")

    return PolicyPricesResponse(
        product_code=policy.product.code,
        currency=policy.currency_id,
        start_date=query.start_date,
        end_date=query.end_date,
        prices=[
            PolicyPriceItem(
                reference_date=price.reference_date,
                unit_price=price.unit_price,
                version=price.version,
                status=PolicyPriceStatus(price.status),
            )
            for price in prices
        ],
    )
