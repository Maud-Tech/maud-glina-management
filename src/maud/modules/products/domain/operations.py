"""Se o produto aceita operações, e por que não. Sem Django, sem banco.

Vale para toda operação: compra, venda, reserva e resgate (decidido com o Victor em 01/12).
Apólice com a vigência vencida bloqueia até alguém estender a vigência (expirar segue manual).

Aceita só com tudo em ordem no dia: produto ativo, apólice ativa e vigente, regulamento vigente,
pelo menos uma conta ativa e custo da seguradora cadastrado (nem que seja zero). Conta e custo
são do módulo accounts: chegam pela leitura registrada (`products.api.register_policy_readiness`).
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
    ACTIVE_ACCOUNT_MISSING = "active_account_missing"
    INSURER_FEE_MISSING = "insurer_fee_missing"
    CAPITAL_MOVEMENT_ACCOUNT_MISSING = "capital_movement_account_missing"
    CASH_ASSET_MISSING = "cash_asset_missing"


BLOCKER_TEXT = {
    OperationBlocker.PRODUCT_NOT_ACTIVE: "produto não está ativo",
    OperationBlocker.POLICY_MISSING: "sem apólice",
    OperationBlocker.POLICY_EXPIRED: "apólice expirada",
    OperationBlocker.POLICY_NOT_IN_FORCE: "apólice fora da vigência (estenda a vigência)",
    OperationBlocker.MANDATE_NOT_IN_FORCE: "sem regulamento vigente",
    OperationBlocker.ACTIVE_ACCOUNT_MISSING: "sem conta ativa",
    OperationBlocker.INSURER_FEE_MISSING: "sem custo da seguradora",
    OperationBlocker.CAPITAL_MOVEMENT_ACCOUNT_MISSING: (
        "sem conta padrão para aportes e resgates na moeda-base"
    ),
    OperationBlocker.CASH_ASSET_MISSING: "sem ativo de caixa na moeda-base",
}


def operation_blockers(
    *,
    product_status: ProductStatus,
    policy_status: PolicyStatus | None,
    policy_from: date | None,
    policy_until: date | None,
    has_mandate_in_force: bool,
    on: date,
    has_active_account: bool = False,
    has_insurer_fee: bool = False,
    has_capital_movement_account: bool = True,
    has_cash_asset: bool = True,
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
    if policy_status is PolicyStatus.ACTIVE:  # sem apólice, ou expirada, o motivo já está dado
        if not has_active_account:
            found.append(OperationBlocker.ACTIVE_ACCOUNT_MISSING)
        if not has_insurer_fee:
            found.append(OperationBlocker.INSURER_FEE_MISSING)
        if not has_capital_movement_account:
            found.append(OperationBlocker.CAPITAL_MOVEMENT_ACCOUNT_MISSING)
        if not has_cash_asset:
            found.append(OperationBlocker.CASH_ASSET_MISSING)
    return tuple(found)
