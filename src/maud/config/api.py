"""Monta a API pública: um router por módulo, autenticação e tradução de erros de domínio."""

from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpRequest, HttpResponse
from ninja import NinjaAPI
from ninja.operation import Operation

from maud.modules.accounts import routes as accounts_routes
from maud.modules.assets import routes as assets_routes
from maud.modules.example import routes as example_routes
from maud.modules.positions import routes as positions_routes
from maud.modules.products import routes as products_routes
from maud.shared.errors import ConflictError, DomainError, NotFoundError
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
    # tests/architecture/test_security.py recusa.
    auth=ApiKey(),
    # Swagger em /api/v1/docs e o schema em /api/v1/openapi.json: só com login de staff do admin.
    docs_decorator=staff_member_required,
)

api.add_router("/example", example_routes.router)
api.add_router("/assets", assets_routes.router)
api.add_router("/products", products_routes.router)
api.add_router("", products_routes.policy_price_router)
api.add_router("", products_routes.policy_prices_router)
api.add_router("", positions_routes.router)
# Caminho inteiro nas rotas (/policies...): o módulo ganha outros recursos sem mudar prefixo.
api.add_router("", accounts_routes.router)


def _error(request: HttpRequest, exc: DomainError, status: int) -> HttpResponse:
    return api.create_response(request, {"code": exc.code, "message": exc.message}, status=status)


@api.exception_handler(NotFoundError)
def _not_found(request: HttpRequest, exc: NotFoundError) -> HttpResponse:
    return _error(request, exc, 404)


@api.exception_handler(ConflictError)
def _conflict(request: HttpRequest, exc: ConflictError) -> HttpResponse:
    return _error(request, exc, 409)


@api.exception_handler(DomainError)
def _domain(request: HttpRequest, exc: DomainError) -> HttpResponse:
    return _error(request, exc, 422)
