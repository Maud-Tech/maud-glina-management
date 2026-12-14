"""Erros de negócio. A API traduz: NotFound→404, Conflict→409, Forbidden→403, demais→422.

Tradução em maud.config.api.
"""


class DomainError(Exception):
    """Regra de negócio violada. `code` é estável e faz parte do contrato da API."""

    code: str = "domain_error"

    def __init__(
        self, message: str, *, code: str | None = None, details: dict[str, object] | None = None
    ) -> None:
        super().__init__(message)
        self.message = message
        # Campos extras da resposta, ao lado de `code` e `message` (ex.: `open_items`).
        self.details = details or {}
        if code is not None:
            self.code = code


class NotFoundError(DomainError):
    code = "not_found"


class ConflictError(DomainError):
    code = "conflict"


class ForbiddenError(DomainError):
    """Quem chamou é conhecido, mas não tem permissão para esta rota (ex.: chave sem escopo)."""

    code = "forbidden"
