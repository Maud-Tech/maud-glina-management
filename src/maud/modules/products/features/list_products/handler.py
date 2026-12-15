"""Listar produtos. Slice de CONSULTA (só lê). Serve a tela e a API de leitura.

Filtros: código exato; trecho do código, do nome, do número da apólice ou do nome da seguradora;
status; se aceita operações hoje; alterados desde um instante; um produto só (`product_id`) ou
alguns (`product_ids`).
Cada linha traz os dados do cadastro (descrição, lançamento e encerramento), a versão do
regulamento que vale hoje (com o risco), a apólice, se aceita operações (e por que não, em
`domain/operations.py`) e `updated_at`: o último instante em que produto, apólice ou regulamento
mudaram (para quem guarda uma cópia saber o que reler).
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from django.db.models import Q
from ninja import Field, Schema

from maud.modules.entities.api import reference_queryset
from maud.modules.products.domain.mandate import MandateState
from maud.modules.products.domain.operations import operation_blockers
from maud.modules.products.domain.policy import PolicyStatus
from maud.modules.products.domain.product import ProductStatus, normalize_text
from maud.modules.products.models import Mandate, Policy, Product, ProductDocument
from maud.modules.products.readiness import (
    NOT_READY,
    CapitalMovementReadiness,
    PolicyReadinessRequest,
    capital_movement_readiness,
    readiness,
)
from maud.shared.clock import get_clock


class ExposureLimitListItem(Schema):
    id: UUID
    dimension: str
    target: str
    min_pct: Decimal
    max_pct: Decimal


class PendencyListItem(Schema):
    code: str
    message: str


class ProductListItem(Schema):
    id: UUID
    code: str
    name: str
    status: str
    base_currency: str
    description: str = ""
    launch_date: date | None = None
    closing_date: date | None = None
    mandate_version: int | None
    mandate_id: UUID | None = None
    mandate_effective_from: date | None = None
    risk_level: int | None
    target_return_benchmark: str | None = None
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
    mandate_notes: str = ""
    exposure_limits: list[ExposureLimitListItem] = Field(default_factory=list)
    policy_id: UUID | None = None
    policy_number: str | None = None
    policy_status: str | None = None
    policy_effective_from: date | None = None
    policy_effective_until: date | None = None
    insurer_entity_id: UUID | None = None
    insurer_name: str | None = None
    accepts_operations: bool = False
    operation_blockers: list[str] = Field(default_factory=list)
    pendencies: list[PendencyListItem] = Field(default_factory=list)
    active_accounts: int = 0
    as_of: date | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True)
class ListProductsQuery:
    code: str | None = None
    search: str | None = None
    status: str | None = None
    accepts_operations: bool | None = None
    updated_since: datetime | None = None
    product_id: UUID | None = None
    product_ids: tuple[UUID, ...] | None = None


def execute(query: ListProductsQuery) -> list[ProductListItem]:
    products = Product.objects.order_by("code")
    if query.code:
        products = products.filter(code=query.code.strip())
    if query.product_id is not None:
        products = products.filter(pk=query.product_id)
    if query.product_ids is not None:
        products = products.filter(pk__in=query.product_ids)
    search = normalize_text(query.search or "")
    if search:
        insurers = reference_queryset("entity").filter(display_name__icontains=search)
        products = products.filter(
            Q(code__icontains=search)
            | Q(name__icontains=search)
            | Q(policies__policy_number__icontains=search)
            | Q(policies__insurer_entity_id__in=insurers.values("pk"))
        ).distinct()
    if query.status:
        products = products.filter(status=query.status)
    rows = list(products)
    ids = [product.id for product in rows]

    # Versão vigente hoje de cada produto, numa consulta só
    today = get_clock().now().date()
    current: dict[UUID, Mandate] = {}
    for version in (
        Mandate.objects.filter(
            product_id__in=ids, state=MandateState.PUBLISHED.value, effective_from__lte=today
        )
        .prefetch_related("exposure_limits")
        .order_by("product_id", "effective_from")
    ):
        current[version.product_id] = version  # a última de cada produto fica
    policies = {policy.product_id: policy for policy in Policy.objects.filter(product_id__in=ids)}
    policy_contracts = set(
        ProductDocument.objects.filter(
            policy_id__in=[policy.id for policy in policies.values()],
            document_type=ProductDocument.Type.POLICY_CONTRACT,
            archived_at__isnull=True,
        ).values_list("policy_id", flat=True)
    )
    insurer_names = dict(
        reference_queryset("entity")
        .filter(pk__in=[policy.insurer_entity_id for policy in policies.values()])
        .values_list("pk", "display_name")
    )
    # Última mudança: produto, apólice ou qualquer versão do regulamento publicada
    published: dict[UUID, datetime] = {}
    for product_id, moment in Mandate.objects.filter(
        product_id__in=ids, published_at__isnull=False
    ).values_list("product_id", "published_at"):
        if moment is not None:
            published[product_id] = max(moment, published.get(product_id, moment))

    # Conta ativa e custo da seguradora: o accounts responde, em lote (ADR 0012)
    ready = readiness(
        [
            PolicyReadinessRequest(
                policy_id=policy.id,
                insurer_entity_id=policy.insurer_entity_id,
                expired=policy.status == PolicyStatus.EXPIRED.value,
                effective_until=policy.effective_until,
                has_policy_contract=policy.id in policy_contracts,
                has_mandate_in_force=current.get(policy.product_id) is not None,
            )
            for policy in policies.values()
        ],
        today,
    )
    capital_ready = capital_movement_readiness(
        [(policy.id, policy.currency_id) for policy in policies.values()]
    )

    items = []
    for product in rows:
        mandate = current.get(product.id)
        policy = policies.get(product.id)
        policy_ready = ready.get(policy.id, NOT_READY) if policy else NOT_READY
        blockers = operation_blockers(
            product_status=ProductStatus(product.status),
            policy_status=PolicyStatus(policy.status) if policy else None,
            policy_from=policy.effective_from if policy else None,
            policy_until=policy.effective_until if policy else None,
            has_mandate_in_force=mandate is not None,
            on=today,
            has_active_account=policy is not None and policy_ready.has_active_account,
            has_insurer_fee=policy is not None and policy_ready.has_insurer_fee,
            has_capital_movement_account=(
                policy is not None
                and capital_ready.get(
                    policy.id, CapitalMovementReadiness(False, False)
                ).has_default_account
            ),
            has_cash_asset=policy is not None
            and capital_ready.get(policy.id, CapitalMovementReadiness(False, False)).has_cash_asset,
        )
        moments = [product.updated_at, *([policy.updated_at] if policy else [])]
        if product.id in published:
            moments.append(published[product.id])
        items.append(
            ProductListItem(
                id=product.id,
                code=product.code,
                name=product.name,
                status=product.status,
                base_currency=product.base_currency_id,
                description=product.description,
                launch_date=product.launch_date,
                closing_date=product.closing_date,
                mandate_version=mandate.version if mandate else None,
                mandate_id=mandate.id if mandate else None,
                mandate_effective_from=mandate.effective_from if mandate else None,
                risk_level=mandate.risk_level if mandate else None,
                target_return_benchmark=mandate.target_return_benchmark if mandate else None,
                target_return_spread_pct=mandate.target_return_spread_pct if mandate else None,
                liquidity_days=mandate.liquidity_days if mandate else None,
                max_average_term_years=mandate.max_average_term_years if mandate else None,
                eligible_asset_classes=list(mandate.eligible_asset_classes) if mandate else [],
                min_initial_amount=mandate.min_initial_amount if mandate else None,
                min_additional_amount=mandate.min_additional_amount if mandate else None,
                subscription_settlement_days=(
                    mandate.subscription_settlement_days if mandate else None
                ),
                min_redemption_amount=mandate.min_redemption_amount if mandate else None,
                min_balance_amount=mandate.min_balance_amount if mandate else None,
                redemption_notice_days=mandate.redemption_notice_days if mandate else None,
                redemption_settlement_days=(
                    mandate.redemption_settlement_days if mandate else None
                ),
                lock_up_months=mandate.lock_up_months if mandate else None,
                mandate_notes=mandate.notes if mandate else "",
                exposure_limits=(
                    [
                        ExposureLimitListItem(
                            id=limit.id,
                            dimension=limit.dimension,
                            target=limit.target,
                            min_pct=limit.min_pct,
                            max_pct=limit.max_pct,
                        )
                        for limit in mandate.exposure_limits.all()
                    ]
                    if mandate
                    else []
                ),
                policy_id=policy.id if policy else None,
                policy_number=policy.policy_number if policy else None,
                policy_status=policy.status if policy else None,
                policy_effective_from=policy.effective_from if policy else None,
                policy_effective_until=policy.effective_until if policy else None,
                insurer_entity_id=policy.insurer_entity_id if policy else None,
                insurer_name=insurer_names.get(policy.insurer_entity_id) if policy else None,
                accepts_operations=not blockers,
                operation_blockers=[blocker.value for blocker in blockers],
                pendencies=[
                    PendencyListItem(code=item.code, message=item.message)
                    for item in policy_ready.pendencies
                ],
                active_accounts=policy_ready.active_accounts,
                as_of=today,
                updated_at=max(moments),
            )
        )
    if query.accepts_operations is not None:
        items = [item for item in items if item.accepts_operations is query.accepts_operations]
    if query.updated_since is not None:
        since = query.updated_since
        items = [item for item in items if item.updated_at and item.updated_at > since]
    return items
