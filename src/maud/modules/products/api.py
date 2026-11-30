"""Fachada pública do módulo products: a ÚNICA coisa que outros módulos podem importar daqui.

Funções recebem e devolvem tipos simples (nunca models do ORM). A leitura pelo app de passivo
será pela API de leitura (task separada), não por esta fachada.
Mudar uma assinatura deste arquivo é mudança de contrato entre frentes: combine antes.
"""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from django.core.exceptions import ValidationError

from maud.modules.products.domain.policy import PolicyStatus
from maud.modules.products.models import Policy, Product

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
