"""Regras puras do prestador: papéis e BIC/SWIFT. Sem Django, sem banco."""

import re
from collections.abc import Iterable
from enum import StrEnum

from maud.shared.errors import DomainError

BIC_PATTERN = re.compile(r"^[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?$")


class ProviderRole(StrEnum):
    INSURER = "INSURER"
    SECURITIZER = "SECURITIZER"
    ASSET_MANAGER = "ASSET_MANAGER"
    STRUCTURER = "STRUCTURER"
    CUSTODIAN = "CUSTODIAN"
    BROKER = "BROKER"
    ADMINISTRATOR = "ADMINISTRATOR"


ROLE_LABELS = {
    ProviderRole.INSURER: "seguradora",
    ProviderRole.SECURITIZER: "securitizadora",
    ProviderRole.STRUCTURER: "estruturadora",
    ProviderRole.CUSTODIAN: "custodiante",
    ProviderRole.BROKER: "corretora",
    ProviderRole.ASSET_MANAGER: "gestora de recursos",
    ProviderRole.ADMINISTRATOR: "administradora",
}


def validate_roles(roles: Iterable[str]) -> tuple[str, ...]:
    """Pelo menos um papel conhecido; devolve sem repetição e em ordem."""
    clean = sorted({role.strip().upper() for role in roles if role.strip()})
    if not clean:
        raise DomainError("Escolha pelo menos um papel.", code="provider_roles_required")
    unknown = [role for role in clean if role not in ProviderRole.__members__]
    if unknown:
        raise DomainError(
            f"Papel desconhecido: {', '.join(unknown)}.", code="provider_role_unknown"
        )
    return tuple(clean)


def normalize_bic(raw: str) -> str:
    """BIC/SWIFT opcional: 8 ou 11 caracteres (banco, país, praça e agência)."""
    bic = raw.strip().upper().replace(" ", "")
    if bic and not BIC_PATTERN.match(bic):
        raise DomainError(
            "BIC/SWIFT tem 8 ou 11 caracteres (ex.: CHASUS33).", code="provider_bic_invalid"
        )
    return bic


def check_active(archived: bool) -> None:
    if archived:
        raise DomainError("Prestador arquivado não muda nem é escolhido.", code="provider_archived")


def check_role(roles: Iterable[str], role: ProviderRole, name: str) -> None:
    if role.value not in set(roles):
        raise DomainError(
            f"{name} não está cadastrado como {ROLE_LABELS[role]}.", code="provider_role_missing"
        )
