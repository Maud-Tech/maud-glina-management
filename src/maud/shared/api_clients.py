"""Clientes da API: emitir, reconhecer e revogar chaves (ADR 0013).

A chave tem a forma `mgk_<prefixo>_<segredo>`. Só o SHA-256 da chave inteira é guardado: quem
lê o banco não consegue chamar a API. O prefixo acha a linha; a comparação é em tempo constante.
As chaves antigas do `MAUD_API_KEYS` (.env) continuam valendo, só para leitura.
"""

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction

from maud.shared.clock import get_clock
from maud.shared.errors import ConflictError, DomainError, NotFoundError
from maud.shared.models import ApiClient

KEY_MARK = "mgk"
SCOPES = frozenset(ApiClient.Scope.values)
_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{2,39}$")
ENV_CLIENT_NAME = "env-key"


@dataclass(frozen=True)
class ApiPrincipal:
    """Quem está chamando. `actor_id` é o usuário de serviço (vazio para chave do .env)."""

    name: str
    scopes: frozenset[str]
    actor_id: int | None


def _digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def issue_key(name: str, scopes: list[str]) -> tuple[ApiClient, str]:
    """Cria o cliente e o usuário de serviço. Devolve a chave: única vez que ela aparece."""
    if not _NAME.match(name):
        raise DomainError(
            "Nome do cliente: 3 a 40 caracteres, letras minúsculas, números e hífen.",
            code="api_client_name_invalid",
        )
    chosen = sorted(set(scopes))
    if not chosen or not set(chosen) <= SCOPES:
        raise DomainError(
            f"Escopos aceitos: {', '.join(sorted(SCOPES))}.", code="api_client_scope_invalid"
        )
    prefix = secrets.token_hex(6)
    key = f"{KEY_MARK}_{prefix}_{secrets.token_urlsafe(32)}"
    with transaction.atomic():
        if ApiClient.objects.filter(name=name).exists():
            raise ConflictError(f"Já existe cliente chamado {name}.", code="api_client_name_taken")
        user = get_user_model().objects.create(
            username=f"api-{name}", first_name="API ·", last_name=name, is_active=True
        )
        user.set_unusable_password()
        user.save(update_fields=["password"])
        client = ApiClient.objects.create(
            name=name, key_prefix=prefix, key_hash=_digest(key), scopes=chosen, user=user
        )
    return client, key


def revoke(name: str) -> ApiClient:
    """Desliga a chave do cliente. O cliente e o usuário ficam (o histórico aponta para eles)."""
    client = ApiClient.objects.filter(name=name).first()
    if client is None:
        raise NotFoundError(f"Cliente {name} não encontrado.", code="api_client_not_found")
    client.is_active = False
    client.revoked_at = get_clock().now()
    client.save(update_fields=["is_active", "revoked_at"])
    return client


def identify(key: str) -> ApiPrincipal | None:
    """Reconhece a chave, ou devolve None (a resposta é o 401 de sempre)."""
    if key.startswith(f"{KEY_MARK}_"):
        return _identify_client(key)
    for accepted in settings.MAUD_API_KEYS:
        if hmac.compare_digest(key.encode(), accepted.encode()):
            return ApiPrincipal(name=ENV_CLIENT_NAME, scopes=frozenset({"read"}), actor_id=None)
    return None


def _identify_client(key: str) -> ApiPrincipal | None:
    parts = key.split("_", 2)
    if len(parts) != 3 or not parts[1]:
        return None
    client = ApiClient.objects.filter(key_prefix=parts[1], is_active=True).first()
    if client is None or not hmac.compare_digest(client.key_hash, _digest(key)):
        return None
    return ApiPrincipal(name=client.name, scopes=frozenset(client.scopes), actor_id=client.user_id)
