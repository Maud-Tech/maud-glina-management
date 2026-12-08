"""Ajudas para testes. Só usado por testes (a fixture `api` está no conftest.py da raiz)."""

from typing import Any

from django.test import Client

TEST_API_KEY = "test-api-key"  # chave do .env (MAUD_API_KEYS): só leitura
_WRITER = object()


def issue_test_key(name: str = "test-writer", scopes: tuple[str, ...] = ("read", "write")) -> str:
    """Cria um cliente de API no banco de teste e devolve a chave (precisa de django_db)."""
    from maud.shared.api_clients import issue_key

    return issue_key(name, list(scopes))[1]


class ApiClient:
    """Cliente HTTP de teste que já fala com /api/v1 autenticado.

    Leitura usa a chave do .env (só leitura). Escrita usa uma chave de cliente com escopo de
    escrita, criada na primeira escrita do teste (ADR 0013).
    """

    def __init__(self, client: Client) -> None:
        self._client = client
        self._write_key: str | None = None

    @property
    def write_key(self) -> str:
        if self._write_key is None:
            self._write_key = issue_test_key()
        return self._write_key

    def get(self, path: str, params: dict[str, str] | None = None) -> Any:
        return self._client.get(
            f"/api/v1{path}",
            params or {},
            headers={"X-Api-Key": TEST_API_KEY},
        )

    def post(
        self,
        path: str,
        body: dict[str, Any],
        *,
        idempotency_key: str = "pedido-1",
        api_key: Any = _WRITER,
        method: str = "post",
    ) -> Any:
        headers = {"Idempotency-Key": idempotency_key}
        key = self.write_key if api_key is _WRITER else api_key
        if key is not None:
            headers["X-Api-Key"] = key

        return getattr(self._client, method)(
            f"/api/v1{path}",
            body,
            content_type="application/json",
            headers=headers,
        )

    def patch(self, path: str, body: dict[str, Any], **options: Any) -> Any:
        return self.post(path, body, method="patch", **options)

    def put(self, path: str, body: dict[str, Any], **options: Any) -> Any:
        return self.post(path, body, method="put", **options)
