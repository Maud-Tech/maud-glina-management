"""Cache em Redis com invalidação por geração (ADR 0017). Leia antes de cachear qualquer coisa.

Como funciona:
- Toda chave carrega a **geração** atual (um código aleatório guardado no Redis).
- Qualquer gravação deste processo no banco (INSERT/UPDATE/DELETE que mudou linha, pela API, pela
  tela, pelo admin, por job do Worker ou pelo `manage.py shell`) troca a geração logo depois do
  commit. As chaves antigas ficam inalcançáveis e somem pelo TTL. Ninguém precisa lembrar de limpar.
- Gravação por fora do app (SQL direto no banco) e `migrate`: rode `python manage.py clear_cache`.
  O deploy já roda ao subir.
- TTL curto (`CACHE_TTL_SECONDS`, 300 s) é a rede de segurança.
- Redis fora do ar: a leitura vai direto ao banco (fail-open), um aviso vai ao log e o processo
  fica `REDIS_RETRY_SECONDS` sem tentar. Quando o Redis volta, a geração é trocada antes de tudo.
  Nunca quebra a resposta por causa do cache.
- Valores são guardados em JSON (nunca pickle): o que vem do Redis não executa código.
- Sem `REDIS_URL` (desenvolvimento, testes), nada é guardado.

O que NÃO cachear: saldo, reserva, operação, qualquer coisa que decide se algo pode ser feito
agora (ex.: `accepts_operations`), dado lido de outro app (ele não troca a nossa geração) e dado
que depende de quem chama (permissão). Dado que depende da data de hoje leva a data em `parts`.
Na dúvida, não cacheie.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
import uuid
from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.backends.base.base import BaseDatabaseWrapper
from pydantic import BaseModel

log = logging.getLogger(__name__)

GENERATION_KEY = "generation"
# Tabelas que não alimentam dado nenhum em cache: gravar nelas não troca a geração.
IGNORED_TABLES = frozenset({"django_session"})

_WRITE = re.compile(r"^\s*(INSERT|UPDATE|DELETE|TRUNCATE|MERGE)\b", re.IGNORECASE)
_CTE_WRITE = re.compile(r"^\s*WITH\b.*\b(INSERT|UPDATE|DELETE)\b", re.IGNORECASE | re.DOTALL)
_TABLE = re.compile(r'^\s*(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+"?(\w+)"?', re.IGNORECASE)


class JsonSerializer:
    """Serializador do RedisCache do Django: JSON em vez de pickle. Inteiro fica cru (INCR)."""

    def dumps(self, obj: Any) -> bytes | int:
        if type(obj) is int:
            return obj
        return json.dumps(obj, separators=(",", ":")).encode()

    def loads(self, data: bytes | int) -> Any:
        if isinstance(data, int):
            return data
        try:
            return int(data)
        except ValueError:
            return json.loads(data)


class _RedisState:
    """Por processo: até quando não tentar o Redis e se alguma troca de geração se perdeu."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.down_until_ns = 0
        self.missed_bump = False

    def reset(self) -> None:
        with self.lock:
            self.down_until_ns = 0
            self.missed_bump = False


redis_state = _RedisState()


def _redis[Result](operation: Callable[[], Result]) -> tuple[bool, Result | None]:
    """Roda uma operação no Redis sem nunca levantar erro. Devolve (deu certo, resultado)."""
    now_ns = time.monotonic_ns()
    with redis_state.lock:
        if now_ns < redis_state.down_until_ns:
            redis_state.missed_bump = True
            return False, None
        missed_bump = redis_state.missed_bump
    try:
        if missed_bump:
            # O Redis voltou: alguma gravação pode não ter trocado a geração. Troca antes de ler.
            cache.set(GENERATION_KEY, uuid.uuid4().hex, timeout=None)
            with redis_state.lock:
                redis_state.missed_bump = False
        return True, operation()
    except Exception:
        with redis_state.lock:
            redis_state.down_until_ns = now_ns + settings.REDIS_RETRY_SECONDS * 1_000_000_000
            redis_state.missed_bump = True
        log.warning("cache: Redis indisponível, indo direto ao banco", exc_info=True)
        return False, None


def current_generation() -> str:
    """A geração atual; se sumiu (Redis reiniciado ou chave despejada), nasce outra aleatória."""
    generation = cache.get(GENERATION_KEY)
    if generation is None:
        cache.add(GENERATION_KEY, uuid.uuid4().hex, timeout=None)
        generation = cache.get(GENERATION_KEY)
    return str(generation)


def bump_generation() -> bool:
    """Troca a geração: tudo o que estava em cache deixa de valer. Nunca levanta erro."""
    ok, _ = _redis(lambda: cache.set(GENERATION_KEY, uuid.uuid4().hex, timeout=None))
    return ok


def cached[Model: BaseModel](
    namespace: str,
    parts: dict[str, Any],
    schema: type[Model],
    compute: Callable[[], Model],
    *,
    ttl: int | None = None,
) -> Model:
    """Lê do cache ou calcula e guarda. `parts` são TODOS os dados que mudam o resultado.

    Erro levantado por `compute` não é guardado. A geração é lida antes de calcular: se alguém
    gravar no meio, o resultado vai para a geração velha, que ninguém mais lê.
    """
    digest = hashlib.sha256(
        json.dumps(parts, sort_keys=True, default=str, separators=(",", ":")).encode()
    ).hexdigest()
    ok, generation = _redis(current_generation)
    if not ok:
        return compute()
    key = f"{namespace}:{generation}:{digest}"
    ok, stored = _redis(lambda: cache.get(key))
    if ok and stored is not None:
        try:
            return schema.model_validate(stored)
        except Exception:
            log.warning("cache: valor inválido descartado (%s)", namespace, exc_info=True)
    value = compute()
    if ok:
        payload = value.model_dump(mode="json")
        _redis(lambda: cache.set(key, payload, timeout=ttl or settings.CACHE_TTL_SECONDS))
    return value


def _changes_data(sql: str, cursor: Any) -> bool:
    if not (_WRITE.match(sql) or _CTE_WRITE.match(sql)):
        return False
    table = _TABLE.match(sql)
    if table is not None and table.group(1) in IGNORED_TABLES:
        return False
    return getattr(cursor, "rowcount", -1) != 0


def _bump_already_queued(connection: BaseDatabaseWrapper) -> bool:
    callbacks: list[Any] = [entry[1] for entry in connection.run_on_commit]
    return any(callback is bump_generation for callback in callbacks)


def detect_writes(
    execute: Callable[..., Any], sql: str, params: Any, many: bool, context: dict[str, Any]
) -> Any:
    """Execute wrapper: depois de uma gravação que mudou linha, troca a geração após o commit."""
    result = execute(sql, params, many, context)
    if _changes_data(sql, context.get("cursor")):
        connection = context["connection"]
        if not connection.in_atomic_block:
            bump_generation()
        elif not _bump_already_queued(connection):
            transaction.on_commit(bump_generation, using=connection.alias, robust=True)
    return result


def install_write_detector(sender: Any, connection: BaseDatabaseWrapper, **kwargs: Any) -> None:
    """Liga o detector em toda conexão (sinal `connection_created`). Fica no início da lista
    para não atrapalhar o `connection.execute_wrapper(...)` de quem empilha e desempilha."""
    if detect_writes not in connection.execute_wrappers:
        connection.execute_wrappers.insert(0, detect_writes)
