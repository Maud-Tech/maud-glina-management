"""O que falta no cadastro de uma apólice. Sem Django, sem banco.

Pendência não é bloqueio: o bloqueio (products, `operation_blockers`) diz se aceita operação hoje;
a pendência diz o que alguém precisa cadastrar ou corrigir. Apólice expirada não tem pendência:
não há mais nada a fazer nela.
"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class Pendency(StrEnum):
    POLICY_PAST_END_DATE = "policy_past_end_date"
    POLICY_CONTRACT_MISSING = "policy_contract_missing"
    MANDATE_NOT_IN_FORCE = "mandate_not_in_force"
    INSURER_FEE_MISSING = "insurer_fee_missing"
    ACTIVE_ACCOUNT_MISSING = "active_account_missing"
    ACCOUNT_IN_DRAFT = "account_in_draft"


PENDENCY_TEXT = {
    Pendency.POLICY_PAST_END_DATE: "A vigência acabou e a apólice não foi expirada.",
    Pendency.POLICY_CONTRACT_MISSING: "Contrato da apólice não anexado.",
    Pendency.MANDATE_NOT_IN_FORCE: "Nenhuma versão do regulamento vale hoje.",
    Pendency.INSURER_FEE_MISSING: "Sem custo da seguradora em vigor.",
    Pendency.ACTIVE_ACCOUNT_MISSING: "Nenhuma conta ativa.",
    Pendency.ACCOUNT_IN_DRAFT: "Há conta em rascunho esperando ativação.",
}


@dataclass(frozen=True)
class PolicyRegistration:
    """O que se sabe do cadastro da apólice no dia."""

    expired: bool
    effective_until: date | None
    has_policy_contract: bool
    has_mandate_in_force: bool
    has_insurer_fee: bool
    active_accounts: int
    draft_accounts: int


def registration_pendencies(registration: PolicyRegistration, on: date) -> tuple[Pendency, ...]:
    if registration.expired:
        return ()
    checks = (
        (
            registration.effective_until is not None and on > registration.effective_until,
            Pendency.POLICY_PAST_END_DATE,
        ),
        (not registration.has_policy_contract, Pendency.POLICY_CONTRACT_MISSING),
        (not registration.has_mandate_in_force, Pendency.MANDATE_NOT_IN_FORCE),
        (not registration.has_insurer_fee, Pendency.INSURER_FEE_MISSING),
        (registration.active_accounts == 0, Pendency.ACTIVE_ACCOUNT_MISSING),
        (registration.draft_accounts > 0, Pendency.ACCOUNT_IN_DRAFT),
    )
    return tuple(pendency for missing, pendency in checks if missing)
