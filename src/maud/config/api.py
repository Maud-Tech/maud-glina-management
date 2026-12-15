"""Monta a API pública: um router por módulo, autenticação e tradução de erros de domínio."""

from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpRequest, HttpResponse
from ninja import NinjaAPI
from ninja.errors import ValidationError
from ninja.operation import Operation

from maud.integration.readers import build_open_items_reader
from maud.modules.accounts import routes as accounts_routes
from maud.modules.assets import routes as assets_routes
from maud.modules.example import routes as example_routes
from maud.modules.onboarding import routes as onboarding_routes
from maud.modules.positions import routes as positions_routes
from maud.modules.products import routes as products_routes
from maud.modules.products.api import configure_open_items_reader
from maud.modules.transactions import routes as transactions_routes
from maud.shared.errors import ConflictError, DomainError, ForbiddenError, NotFoundError
from maud.shared.http import ApiKey


class MaudApi(NinjaAPI):
    def get_openapi_operation_id(self, operation: Operation) -> str:
        """`<módulo>_<função>`, ex.: `example_post_item`.

        O padrão do Ninja usa o caminho Python inteiro, e aí mover uma pasta mudaria o contrato
        (clientes gerados por parceiros quebrariam). Este id só muda se mudar o módulo ou a função.
        """
        parts = operation.view_func.__module__.split(".")
        module = parts[parts.index("modules") + 1] if "modules" in parts else parts[1]
        return f"{module}_{operation.view_func.__name__}"


api = MaudApi(
    title="Maud · Glina · Gestão",
    version="1",
    description=(
        "App de gestão da arquitetura Glina: sabe o que existe e quanto vale. Não conhece cliente."
    ),
    urls_namespace="api-v1",
    # Toda rota exige chave. Rota sem autenticação não existe: o teste de arquitetura
    # tests/architecture/test_security.py recusa. Padrão: escopo de leitura; rota que grava
    # declara `auth=WRITE_KEY` (ADR 0013, tests/architecture/test_write_scope.py).
    auth=ApiKey(),
    # Swagger em /api/v1/docs e o schema em /api/v1/openapi.json: só com login de staff do admin.
    docs_decorator=staff_member_required,
)

api.add_router("/example", example_routes.router)
api.add_router("/assets", assets_routes.router)
api.add_router("/products", products_routes.router)
api.add_router("", products_routes.policy_price_router)
api.add_router("", products_routes.policy_prices_router)
api.add_router("", products_routes.daily_policy_prices_router)
api.add_router("", positions_routes.router)
api.add_router("", transactions_routes.router)
# Caminho inteiro nas rotas (/policies...): o módulo ganha outros recursos sem mudar prefixo.
api.add_router("", accounts_routes.router)
api.add_router("/product-setups", onboarding_routes.router)

# Inativar, encerrar e expirar perguntam ao passivo o que está em aberto (ADR 0015).
configure_open_items_reader(build_open_items_reader())


def _error(request: HttpRequest, exc: DomainError, status: int) -> HttpResponse:
    body = {**exc.details, "code": exc.code, "message": exc.message}
    return api.create_response(request, body, status=status)


@api.exception_handler(NotFoundError)
def _not_found(request: HttpRequest, exc: NotFoundError) -> HttpResponse:
    return _error(request, exc, 404)


@api.exception_handler(ConflictError)
def _conflict(request: HttpRequest, exc: ConflictError) -> HttpResponse:
    return _error(request, exc, 409)


@api.exception_handler(ForbiddenError)
def _forbidden(request: HttpRequest, exc: ForbiddenError) -> HttpResponse:
    return _error(request, exc, 403)


def _field_name(location: tuple[object, ...]) -> str:
    """("body", "body", "terms", "risk_level") -> "terms.risk_level"; ("query", "on") -> "on"."""
    parts = [str(part) for part in location[1:]]
    if location[:1] == ("body",) and parts[:1] == ["body"]:
        parts = parts[1:]
    return ".".join(parts) or "body"


@api.exception_handler(ValidationError)
def _invalid(request: HttpRequest, exc: ValidationError) -> HttpResponse:
    """Corpo, caminho ou filtro fora do formato: 400 com a lista de campos (ADR 0013)."""
    fields = [
        {"field": _field_name(tuple(error.get("loc", ()))), "message": str(error.get("msg", ""))}
        for error in exc.errors
    ]
    body = {"code": "invalid_request", "message": "Pedido fora do formato.", "fields": fields}
    return api.create_response(request, body, status=400)


@api.exception_handler(DomainError)
def _domain(request: HttpRequest, exc: DomainError) -> HttpResponse:
    return _error(request, exc, 422)
