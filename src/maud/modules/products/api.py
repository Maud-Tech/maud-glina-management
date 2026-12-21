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
from django.core.paginator import Paginator
from django.db.models import Count, Q

from maud.modules.products.domain.open_items import ProductOpenItems
from maud.modules.products.domain.policy import PolicyStatus
from maud.modules.products.domain.product import ProductStatus
from maud.modules.products.features.change_product_status.handler import (
    ChangeProductStatusCommand,
)
from maud.modules.products.features.change_product_status.handler import (
    execute as _change_product_status,
)
from maud.modules.products.features.create_product.handler import CreateProductCommand
from maud.modules.products.features.create_product.handler import execute as _create_product
from maud.modules.products.features.create_product.schemas import CreateProductRequest
from maud.modules.products.features.list_products.handler import ListProductsQuery
from maud.modules.products.features.list_products.handler import execute as list_products
from maud.modules.products.features.publish_mandate.handler import PublishMandateCommand
from maud.modules.products.features.publish_mandate.handler import execute as _publish_mandate
from maud.modules.products.features.register_policy.handler import RegisterPolicyCommand
from maud.modules.products.features.register_policy.handler import execute as _register_policy
from maud.modules.products.features.register_policy.schemas import RegisterPolicyRequest
from maud.modules.products.features.replace_policy_price.handler import (
    delete_from as _delete_policy_prices_from,
)
from maud.modules.products.features.replace_policy_price.handler import (
    execute as _replace_policy_price,
)
from maud.modules.products.features.replace_policy_price.handler import (
    open_preliminary as _open_preliminary_policy_price,
)
from maud.modules.products.features.start_mandate_draft.handler import StartMandateDraftCommand
from maud.modules.products.features.start_mandate_draft.handler import (
    execute as _start_mandate_draft,
)
from maud.modules.products.features.update_mandate_draft.handler import (
    UpdateMandateDraftCommand,
)
from maud.modules.products.features.update_mandate_draft.handler import (
    execute as _update_mandate_draft,
)
from maud.modules.products.features.update_mandate_draft.schemas import (
    ExposureLimitRequest,
    MandateTermsRequest,
    UpdateMandateDraftRequest,
)
from maud.modules.products.models import Policy, Product, ProductDocument
from maud.modules.products.readiness import (
    CapitalMovementReadiness,
    CapitalMovementReadinessReader,
    PolicyPendency,
    PolicyReadiness,
    PolicyReadinessRequest,
    ReadinessReader,
    register,
    register_capital_movement,
)
from maud.modules.products.responses import MandateResponse, PolicyResponse, ProductResponse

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


@dataclass(frozen=True)
class PolicyOption:
    id: UUID
    policy_number: str
    product_name: str
    currency: str
    status: str


@dataclass(frozen=True)
class PolicyOptionPage:
    items: tuple[PolicyOption, ...]
    number: int
    pages: int
    total: int

    @property
    def has_previous(self) -> bool:
        return self.number > 1

    @property
    def has_next(self) -> bool:
        return self.number < self.pages


def policy_options() -> tuple[PolicyOption, ...]:
    """Apólices registradas para seletores operacionais, sem expor ORM."""
    policies = Policy.objects.select_related("product").order_by("policy_number")
    return tuple(
        PolicyOption(
            id=policy.id,
            policy_number=policy.policy_number,
            product_name=policy.product.name,
            currency=policy.currency_id,
            status=policy.status,
        )
        for policy in policies
    )


def policy_option(policy_id: UUID) -> PolicyOption | None:
    """Uma apólice pronta para cabeçalhos e seletores operacionais."""
    policy = Policy.objects.select_related("product").filter(pk=policy_id).first()
    if policy is None:
        return None
    return PolicyOption(
        id=policy.id,
        policy_number=policy.policy_number,
        product_name=policy.product.name,
        currency=policy.currency_id,
        status=policy.status,
    )


def paged_policy_options(
    *,
    search: str = "",
    currency: str = "",
    include_ids: frozenset[UUID] | None = None,
    exclude_ids: frozenset[UUID] = frozenset(),
    page: int = 1,
    page_size: int = 50,
) -> PolicyOptionPage:
    """Página de apólices para filas operacionais, filtrada no banco."""
    policies = Policy.objects.select_related("product").order_by("policy_number", "id")
    if search.strip():
        term = search.strip()
        policies = policies.filter(
            Q(policy_number__icontains=term)
            | Q(product__code__icontains=term)
            | Q(product__name__icontains=term)
        )
    if currency:
        policies = policies.filter(currency_id=currency)
    if include_ids is not None:
        policies = policies.filter(id__in=include_ids)
    if exclude_ids:
        policies = policies.exclude(id__in=exclude_ids)
    result = Paginator(policies, page_size).get_page(page)
    return PolicyOptionPage(
        items=tuple(
            PolicyOption(
                id=policy.id,
                policy_number=policy.policy_number,
                product_name=policy.product.name,
                currency=policy.currency_id,
                status=policy.status,
            )
            for policy in result.object_list
        ),
        number=result.number,
        pages=result.paginator.num_pages,
        total=result.paginator.count,
    )


def policy_currency_options() -> tuple[str, ...]:
    """Moedas usadas por apólices, para filtros operacionais."""
    return tuple(
        Policy.objects.order_by("currency_id").values_list("currency_id", flat=True).distinct()
    )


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


def register_capital_movement_readiness(reader: CapitalMovementReadinessReader) -> None:
    register_capital_movement(reader)


# --- Escrita (ADR 0013): as mesmas slices da tela, para a criação completa (`onboarding`). ---
PRODUCT_ACTIVE = ProductStatus.ACTIVE.value


def create_product(actor_id: int, request: CreateProductRequest) -> ProductResponse:
    """Produto em rascunho (slice `create_product`)."""
    return _create_product(CreateProductCommand(actor_id=actor_id, **request.model_dump()))


def register_policy(
    actor_id: int, product_id: UUID, request: RegisterPolicyRequest
) -> PolicyResponse:
    """Apólice do produto (slice `register_policy`)."""
    return _register_policy(
        RegisterPolicyCommand(actor_id=actor_id, product_id=product_id, **request.model_dump())
    )


def set_up_mandate(
    actor_id: int,
    product_id: UUID,
    draft: UpdateMandateDraftRequest,
    *,
    publish_from: date | None = None,
) -> MandateResponse:
    """Abre o rascunho, grava termos e limites e, se `publish_from`, publica (três slices)."""
    mandate = _start_mandate_draft(
        StartMandateDraftCommand(actor_id=actor_id, product_id=product_id)
    )
    mandate = _update_mandate_draft(
        UpdateMandateDraftCommand(
            actor_id=actor_id,
            mandate_id=mandate.id,
            terms=draft.terms.to_terms(),
            limits=tuple(limit.to_terms() for limit in draft.limits),
            reason=draft.reason,
        )
    )
    if publish_from is None:
        return mandate
    return _publish_mandate(
        PublishMandateCommand(actor_id=actor_id, mandate_id=mandate.id, effective_from=publish_from)
    )


def change_product_status(
    actor_id: int, product_id: UUID, status: str, reason: str = ""
) -> ProductResponse:
    """Ativar, inativar ou encerrar o produto (slice `change_product_status`)."""
    return _change_product_status(
        ChangeProductStatusCommand(
            actor_id=actor_id, product_id=product_id, status=status, reason=reason
        )
    )


from maud.modules.products.ports import (  # noqa: E402
    OpenItemsReader,
    OpenItemsReadError,
    configure_open_items_reader,
)

__all__ = [
    "POLICY_ACTIVE",
    "POLICY_EXPIRED",
    "PRODUCT_ACTIVE",
    "CapitalMovementReadiness",
    "CreateProductRequest",
    "ExposureLimitRequest",
    "MandateResponse",
    "MandateTermsRequest",
    "OpenItemsReadError",
    "OpenItemsReader",
    "PolicyOption",
    "PolicyOverview",
    "PolicyPendency",
    "PolicyReadiness",
    "PolicyReadinessRequest",
    "PolicyResponse",
    "PolicyView",
    "ProductOpenItems",
    "ProductResponse",
    "ProductView",
    "RegisterPolicyRequest",
    "UpdateMandateDraftRequest",
    "change_product_status",
    "configure_open_items_reader",
    "create_product",
    "delete_policy_prices_from",
    "expired_policy_ids",
    "open_preliminary_policy_price",
    "policy_options",
    "policy_overviews",
    "policy_view",
    "policy_view_by_product_code",
    "product_status_counts",
    "product_status_labels",
    "product_view",
    "register_capital_movement_readiness",
    "register_policy",
    "register_policy_readiness",
    "replace_policy_price",
    "set_up_mandate",
]


def replace_policy_price(policy_id: UUID, reference_date: date, unit_price: Decimal) -> None:
    """Substitui o preço calculado do dia fechado, tornando-o definitivo."""
    _replace_policy_price(policy_id, reference_date, unit_price)


def open_preliminary_policy_price(policy_id: UUID, reference_date: date) -> None:
    """Abre cota provisória: 100 no primeiro dia, depois a última cota final."""
    _open_preliminary_policy_price(policy_id, reference_date)


def delete_policy_prices_from(policy_id: UUID, reference_date: date) -> None:
    """Remove a série que será reconstruída pelo reprocessamento."""
    _delete_policy_prices_from(policy_id, reference_date)
