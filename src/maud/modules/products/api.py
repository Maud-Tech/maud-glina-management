"""Fachada pública do módulo products: a ÚNICA coisa que outros módulos podem importar daqui.

Funções recebem e devolvem tipos simples (nunca models do ORM). Quem é de fora lê pela API de
leitura (`/api/v1/products`, `/api/v1/policies`), não por esta fachada.
Mudar uma assinatura deste arquivo é mudança de contrato entre frentes: combine antes.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db.models import Count

from maud.modules.products.domain.policy import PolicyStatus
from maud.modules.products.features.list_products.handler import ListProductsQuery
from maud.modules.products.features.list_products.handler import execute as list_products
from maud.modules.products.models import Policy, Product, ProductDocument
from maud.modules.products.readiness import PolicyReadiness, ReadinessReader, register

POLICY_ACTIVE = PolicyStatus.ACTIVE.value
POLICY_EXPIRED = PolicyStatus.EXPIRED.value


@dataclass(frozen=True)
class PolicyView:
    id: UUID
    product_id: UUID
    product_code: str
    policy_number: str
    insurer_entity_id: UUID
    currency: str
    status: str
    effective_from: date
    effective_until: date | None


def policy_view(policy_id: UUID) -> PolicyView | None:
    """A apólice como os outros módulos a veem; None se não existe."""
    try:
        policy = Policy.objects.select_related("product").get(pk=policy_id)
    except (Policy.DoesNotExist, ValidationError, ValueError):
        return None
    return PolicyView(
        id=policy.id,
        product_id=policy.product_id,
        product_code=policy.product.code,
        policy_number=policy.policy_number,
        insurer_entity_id=policy.insurer_entity_id,
        currency=policy.currency_id,
        status=policy.status,
        effective_from=policy.effective_from,
        effective_until=policy.effective_until,
    )


def policy_view_by_product_code(product_code: str) -> PolicyView | None:
    """A apólice identificada pelo código compartilhado do produto."""
    policy_id = (
        Policy.objects.filter(product__code=product_code.strip())
        .values_list("id", flat=True)
        .first()
    )
    return policy_view(policy_id) if policy_id is not None else None


@dataclass(frozen=True)
class ProductView:
    id: UUID
    code: str
    name: str
    status: str
    base_currency: str
    policy_id: UUID | None


def product_view(product_id: UUID) -> ProductView | None:
    """O produto como os outros módulos o veem (ex.: cabeçalho da aba Contas).

    None se não existe.
    """
    try:
        product = Product.objects.get(pk=product_id)
    except (Product.DoesNotExist, ValidationError, ValueError):
        return None
    policy_id = Policy.objects.filter(product_id=product.id).values_list("id", flat=True).first()
    return ProductView(
        id=product.id,
        code=product.code,
        name=product.name,
        status=product.status,
        base_currency=product.base_currency_id,
        policy_id=policy_id,
    )


def expired_policy_ids() -> list[UUID]:
    """Apólices expiradas (as contas delas são encerradas pelo módulo accounts)."""
    return list(Policy.objects.filter(status=POLICY_EXPIRED).values_list("id", flat=True))


@dataclass(frozen=True)
class PolicyOverview:
    """A apólice com o produto dela, a situação do dia e o que o products sabe do cadastro."""

    id: UUID
    policy_number: str
    status: str
    issue_date: date | None
    effective_from: date
    effective_until: date | None
    currency: str
    insurer_entity_id: UUID
    insurer_name: str
    product_id: UUID
    product_code: str
    product_name: str
    product_status: str
    mandate_version: int | None
    target_return_benchmark: str | None
    target_return_spread_pct: Decimal | None
    accepts_operations: bool
    operation_blockers: tuple[str, ...]
    has_policy_contract: bool
    as_of: date
    updated_at: datetime


def policy_overviews(
    *, policy_id: UUID | None = None, status: str | None = None
) -> list[PolicyOverview]:
    """Apólices (todas, de um status ou uma só), em ordem de número. Só leitura."""
    policies = Policy.objects.all()
    if policy_id is not None:
        policies = policies.filter(pk=policy_id)
    if status is not None:
        policies = policies.filter(status=status)
    currencies = dict(policies.values_list("id", "currency_id"))
    issue_dates = dict(policies.values_list("id", "issue_date"))
    product_ids = tuple(policies.values_list("product_id", flat=True))
    if not product_ids:
        return []
    items = list_products(ListProductsQuery(product_ids=product_ids))
    with_contract = set(
        ProductDocument.objects.filter(
            policy_id__in=[item.policy_id for item in items],
            document_type=ProductDocument.Type.POLICY_CONTRACT,
            archived_at__isnull=True,
        ).values_list("policy_id", flat=True)
    )
    overviews = [
        PolicyOverview(
            id=item.policy_id,
            policy_number=item.policy_number or "",
            status=item.policy_status or "",
            issue_date=issue_dates.get(item.policy_id),
            effective_from=item.policy_effective_from,
            effective_until=item.policy_effective_until,
            currency=currencies.get(item.policy_id, item.base_currency),
            insurer_entity_id=item.insurer_entity_id,
            insurer_name=item.insurer_name or "",
            product_id=item.id,
            product_code=item.code,
            product_name=item.name,
            product_status=item.status,
            mandate_version=item.mandate_version,
            target_return_benchmark=item.target_return_benchmark,
            target_return_spread_pct=item.target_return_spread_pct,
            accepts_operations=item.accepts_operations,
            operation_blockers=tuple(item.operation_blockers),
            has_policy_contract=item.policy_id in with_contract,
            as_of=item.as_of,
            updated_at=item.updated_at,
        )
        for item in items
        if item.policy_id in currencies
        and item.policy_effective_from is not None
        and item.insurer_entity_id is not None
        and item.as_of is not None
        and item.updated_at is not None
    ]
    return sorted(overviews, key=lambda overview: overview.policy_number)


def product_status_counts() -> dict[str, int]:
    """Quantos produtos há em cada status (status sem produto fica de fora)."""
    return dict(
        Product.objects.values("status").annotate(total=Count("id")).values_list("status", "total")
    )


def product_status_labels() -> dict[str, str]:
    """Nome de cada status do produto na tela, na ordem do ciclo de vida."""
    return dict(Product.Status.choices)


def register_policy_readiness(reader: ReadinessReader) -> None:
    """O accounts registra, ao subir, quem responde "tem conta ativa e custo da seguradora?"
    para a regra de operações (ADR 0012). O products não importa o accounts."""
    register(reader)


__all__ = [
    "POLICY_ACTIVE",
    "POLICY_EXPIRED",
    "PolicyOverview",
    "PolicyReadiness",
    "PolicyView",
    "ProductView",
    "expired_policy_ids",
    "policy_overviews",
    "policy_view",
    "policy_view_by_product_code",
    "product_status_counts",
    "product_status_labels",
    "product_view",
    "register_policy_readiness",
]
