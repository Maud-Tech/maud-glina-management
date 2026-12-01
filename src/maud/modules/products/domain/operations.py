"""Se o produto aceita operações, e por que não. Sem Django, sem banco.

Vale para toda operação: compra, venda, reserva e resgate (decidido com o Victor em 01/12).

Aceita só com tudo em ordem no dia: produto ativo, apólice ativa e vigente, regulamento vigente.
Inativo é a pausa: volta a aceitar quando reativar. Expirado e encerrado não aceitam mais.
Quem registra a operação confere aqui antes (pela API de leitura); este app não registra operação.
"""

from datetime import date
from enum import StrEnum

from maud.modules.products.domain.policy import PolicyStatus
from maud.modules.products.domain.product import ProductStatus


class OperationBlocker(StrEnum):
    PRODUCT_NOT_ACTIVE = "product_not_active"
    POLICY_MISSING = "policy_missing"
    POLICY_EXPIRED = "policy_expired"
    POLICY_NOT_IN_FORCE = "policy_not_in_force"
    MANDATE_NOT_IN_FORCE = "mandate_not_in_force"


BLOCKER_TEXT = {
    OperationBlocker.PRODUCT_NOT_ACTIVE: "produto não está ativo",
    OperationBlocker.POLICY_MISSING: "sem apólice",
    OperationBlocker.POLICY_EXPIRED: "apólice expirada",
    OperationBlocker.POLICY_NOT_IN_FORCE: "apólice fora da vigência",
    OperationBlocker.MANDATE_NOT_IN_FORCE: "sem regulamento vigente",
}


def operation_blockers(
    *,
    product_status: ProductStatus,
    policy_status: PolicyStatus | None,
    policy_from: date | None,
    policy_until: date | None,
    has_mandate_in_force: bool,
    on: date,
) -> tuple[OperationBlocker, ...]:
    """Tudo o que impede operação no dia `on`; vazio = aceita."""
    found = []
    if product_status is not ProductStatus.ACTIVE:
        found.append(OperationBlocker.PRODUCT_NOT_ACTIVE)
    if policy_status is None or policy_from is None:
        found.append(OperationBlocker.POLICY_MISSING)
    elif policy_status is PolicyStatus.EXPIRED:
        found.append(OperationBlocker.POLICY_EXPIRED)
    elif on < policy_from or (policy_until is not None and on > policy_until):
        found.append(OperationBlocker.POLICY_NOT_IN_FORCE)
    if not has_mandate_in_force:
        found.append(OperationBlocker.MANDATE_NOT_IN_FORCE)
    return tuple(found)
