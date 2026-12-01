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
class PolicyReadiness:
    has_active_account: bool
    has_insurer_fee: bool


NOT_READY = PolicyReadiness(has_active_account=False, has_insurer_fee=False)

# (apólice, empresa seguradora) de cada apólice e o dia -> o que vale para cada apólice
ReadinessReader = Callable[[list[tuple[UUID, UUID]], date], dict[UUID, PolicyReadiness]]

_reader: ReadinessReader | None = None


def register(reader: ReadinessReader) -> None:
    global _reader
    _reader = reader


def readiness(policies: list[tuple[UUID, UUID]], on: date) -> dict[UUID, PolicyReadiness]:
    if _reader is None or not policies:
        return {}
    return _reader(policies, on)
