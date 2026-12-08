"""Autenticação da API: chave no header X-Api-Key, com escopo por rota (ADR 0013).

Ponto único de autenticação: trocar o esquema (HMAC, mTLS, OAuth) aqui não muda nenhuma slice.
O esquema combinado com cada parceiro fica no contrato dele (docs/contracts/).

- Chave desconhecida ou revogada: 401 (o Ninja responde).
- Chave conhecida sem o escopo da rota: 403 `forbidden`.
- `request.auth` é o `ApiPrincipal`; a escrita usa `api_actor(request)` como autor do histórico.
"""

from django.http import HttpRequest
from ninja.security import APIKeyHeader

from maud.shared.api_clients import ApiPrincipal, identify
from maud.shared.errors import ForbiddenError


class ApiKey(APIKeyHeader):
    param_name = "X-Api-Key"

    def __init__(self, scope: str = "read") -> None:
        super().__init__()
        self.scope = scope

    def authenticate(self, request: HttpRequest, key: str | None) -> ApiPrincipal | None:
        if not key:
            return None
        principal = identify(key)
        if principal is None:
            return None
        if self.scope not in principal.scopes:
            raise ForbiddenError(f"Esta chave não tem permissão de {self.scope}.", code="forbidden")
        return principal


# Rotas que gravam: `@router.post(..., auth=WRITE_KEY)`. O teste de arquitetura confere.
WRITE_KEY = ApiKey(scope="write")


def api_actor(request: HttpRequest) -> int:
    """Usuário de serviço do cliente que chamou: o autor da escrita no histórico."""
    principal = getattr(request, "auth", None)
    if not isinstance(principal, ApiPrincipal) or principal.actor_id is None:
        raise ForbiddenError("Esta chave não pode gravar.", code="forbidden")
    return principal.actor_id


def api_client_name(request: HttpRequest) -> str:
    principal = getattr(request, "auth", None)
    return principal.name if isinstance(principal, ApiPrincipal) else ""
