"""Ler o último preço da apólice conhecido na data solicitada.

O preço persistido é versionado e imutável. Enquanto o cálculo real não existe, uma apólice sem
preço devolve o fallback temporário explicitamente marcado como provisório e padrão.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from django.conf import settings
from ninja import Schema

from maud.modules.products.domain.policy import PolicyPriceStatus
from maud.modules.products.models import Policy, PolicyPrice
from maud.shared.errors import DomainError, NotFoundError

PRICE_QUANTUM = Decimal("0.000000000001")


class PolicyPriceResponse(Schema):
    product_code: str
    unit_price: Decimal
    currency: str
    reference_date: date
    version: int | None
    status: PolicyPriceStatus
    is_default: bool


@dataclass(frozen=True)
class GetPolicyPriceQuery:
    product_code: str
    currency: str
    on: date


def execute(query: GetPolicyPriceQuery) -> PolicyPriceResponse:
    # 1. Resolve a apólice pelo código compartilhado do produto.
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

    # 2. Na data, a maior versão do dia mais recente vence.
    price = (
        PolicyPrice.objects.filter(policy=policy, reference_date__lte=query.on)
        .order_by("-reference_date", "-version")
        .first()
    )
    if price is not None:
        return PolicyPriceResponse(
            product_code=policy.product.code,
            unit_price=price.unit_price,
            currency=policy.currency_id,
            reference_date=price.reference_date,
            version=price.version,
            status=PolicyPriceStatus(price.status),
            is_default=False,
        )

    # 3. Fallback temporário, visível no contrato e desligável por configuração.
    if not settings.ENABLE_DEFAULT_POLICY_PRICE:
        raise NotFoundError("Preço não disponível.", code="price_not_available")
    try:
        default_price = Decimal(settings.DEFAULT_POLICY_PRICE).quantize(PRICE_QUANTUM)
    except InvalidOperation as error:
        raise RuntimeError("DEFAULT_POLICY_PRICE inválido") from error
    if not default_price.is_finite() or default_price <= 0:
        raise RuntimeError("DEFAULT_POLICY_PRICE deve ser positivo")
    return PolicyPriceResponse(
        product_code=policy.product.code,
        unit_price=default_price,
        currency=policy.currency_id,
        reference_date=query.on,
        version=None,
        status=PolicyPriceStatus.PRELIMINARY,
        is_default=True,
    )
