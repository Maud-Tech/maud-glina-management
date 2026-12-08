"""Escrita pela API no mesmo padrão em toda rota (ADR 0013): idempotência e ensaio (`dry_run`).

- A `Idempotency-Key` vale por cliente e por rota: repetir devolve a resposta gravada.
- `dry_run=True` executa tudo numa transação desfeita no fim: confere as regras de verdade e
  devolve o que seria gravado, sem gravar nada (nem a chave de idempotência).
"""

from collections.abc import Callable, Mapping
from typing import Any

from django.db import transaction
from django.http import HttpRequest
from pydantic import BaseModel

from maud.shared.http import api_client_name
from maud.shared.idempotency import run_idempotent

CREATED = 201
DRY_RUN_OK = 200


def run_api_write[T: BaseModel](
    request: HttpRequest,
    *,
    operation_name: str,
    idempotency_key: str,
    payload: Mapping[str, Any],
    response_model: type[T],
    operation: Callable[[], T],
    dry_run: bool = False,
) -> T:
    scope = f"api:{api_client_name(request)}:{operation_name}"[:100]

    def run() -> T:
        return run_idempotent(
            scope=scope,
            key=idempotency_key,
            request=payload,
            response_model=response_model,
            operation=operation,
        )

    if not dry_run:
        return run()
    with transaction.atomic():
        result = run()
        transaction.set_rollback(True)
    return result


def write_status(dry_run: bool, done: int = CREATED) -> int:
    """201 (ou 200) quando grava; 200 no ensaio, que não grava nada."""
    return DRY_RUN_OK if dry_run else done
