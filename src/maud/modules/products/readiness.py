"""O que o products precisa saber do accounts para dizer se a apólice aceita operações.

O products não lê contas (camada de baixo). O accounts registra aqui, ao subir o app, uma
função que responde por muitas apólices de uma vez (ADR 0012). Sem registro, a resposta é
"não tem": a regra falha fechada (bloqueia) em vez de liberar sem saber.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from uuid import UUID


@dataclass(frozen=True)
class PolicyReadinessRequest:
    policy_id: UUID
    insurer_entity_id: UUID
    expired: bool
    effective_until: date | None
    has_policy_contract: bool
    has_mandate_in_force: bool


@dataclass(frozen=True)
class PolicyPendency:
    code: str
    message: str


@dataclass(frozen=True)
class PolicyReadiness:
    has_active_account: bool
    has_insurer_fee: bool
    active_accounts: int = 0
    pendencies: tuple[PolicyPendency, ...] = ()


NOT_READY = PolicyReadiness(has_active_account=False, has_insurer_fee=False)

# (apólice, empresa seguradora) de cada apólice e o dia -> o que vale para cada apólice
ReadinessReader = Callable[[list[PolicyReadinessRequest], date], dict[UUID, PolicyReadiness]]


@dataclass(frozen=True)
class CapitalMovementReadiness:
    has_default_account: bool
    has_cash_asset: bool


CapitalMovementReadinessReader = Callable[
    [list[tuple[UUID, str]]], dict[UUID, CapitalMovementReadiness]
]

_reader: ReadinessReader | None = None
_capital_movement_reader: CapitalMovementReadinessReader | None = None


def register(reader: ReadinessReader) -> None:
    global _reader
    _reader = reader


def register_capital_movement(reader: CapitalMovementReadinessReader) -> None:
    global _capital_movement_reader
    _capital_movement_reader = reader


def readiness(policies: list[PolicyReadinessRequest], on: date) -> dict[UUID, PolicyReadiness]:
    if _reader is None or not policies:
        return {}
    return _reader(policies, on)


def capital_movement_readiness(
    policies: list[tuple[UUID, str]],
) -> dict[UUID, CapitalMovementReadiness]:
    if _capital_movement_reader is None or not policies:
        return {}
    return _capital_movement_reader(policies)
