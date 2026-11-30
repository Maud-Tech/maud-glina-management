"""Toda rota é protegida: a API exige chave, o Swagger exige login de staff e as telas exigem login.

Rota pública só a da lista PUBLIC_ROUTES, cada uma com o motivo.
"""

import re
from collections.abc import Iterator

import pytest
from django.contrib.auth.models import User
from django.test import Client
from django.urls import URLPattern, URLResolver, get_resolver

from maud.config.api import api

PUBLIC_ROUTES = {
    "health": "verificação de saúde do compose/servidor; não devolve dado nenhum",
    "login/": "tela de entrar",
    "logout/": "sair; sem sessão não há o que encerrar",
    "branding/<str:kind>": "logotipo e ícone da gestora, que aparecem na tela de entrar",
}
SKIPPED_PREFIXES = ("api/v1/", "admin/")  # API: chave (testes abaixo); admin: login do Django
DOCS_URLS = ("/api/v1/docs", "/api/v1/openapi.json")
ZERO_UUID = "00000000-0000-0000-0000-000000000000"


def screen_routes(patterns: list[URLPattern | URLResolver], prefix: str = "") -> Iterator[str]:
    for pattern in patterns:
        route = prefix + str(pattern.pattern)
        if route.startswith(SKIPPED_PREFIXES):
            continue
        if isinstance(pattern, URLResolver):
            yield from screen_routes(pattern.url_patterns, route)
        else:
            yield route


def concrete_url(route: str) -> str:
    url = re.sub(r"<uuid:\w+>", ZERO_UUID, route)
    return "/" + re.sub(r"<\w+:\w+>|<\w+>", "1", url)


def test_every_api_operation_requires_authentication() -> None:
    schema = api.get_openapi_schema()
    unprotected = [
        f"{method.upper()} {path}"
        for path, operations in schema["paths"].items()
        for method, operation in operations.items()
        if not operation.get("security")
    ]
    assert not unprotected, f"Rotas sem autenticação: {unprotected}"


def test_every_api_operation_without_key_returns_401() -> None:
    client = Client()
    accepted = []
    for path, operations in api.get_openapi_schema()["paths"].items():
        url = re.sub(r"\{[^}]+\}", ZERO_UUID, path)
        for method in operations:
            status = getattr(client, method)(url).status_code
            if status != 401:
                accepted.append(f"{method.upper()} {path} -> {status}")
    assert not accepted, f"Responderam sem chave: {accepted}"


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["get", "post"])
def test_every_screen_without_login_redirects_to_login(method: str) -> None:
    client = Client()
    open_screens = []
    for route in screen_routes(get_resolver().url_patterns):
        if route in PUBLIC_ROUTES:
            continue
        response = getattr(client, method)(concrete_url(route))
        if response.status_code != 302 or "/login/" not in response["Location"]:
            open_screens.append(f"{method.upper()} /{route} -> {response.status_code}")
    assert not open_screens, f"Telas abertas sem login (ou ponha em PUBLIC_ROUTES): {open_screens}"


@pytest.mark.django_db
@pytest.mark.parametrize("url", DOCS_URLS)
def test_swagger_without_login_redirects_to_admin_login(url: str) -> None:
    response = Client().get(url)

    assert response.status_code == 302
    assert "/admin/login/" in response["Location"]


@pytest.mark.django_db
@pytest.mark.parametrize("url", DOCS_URLS)
def test_swagger_opens_for_staff(url: str) -> None:
    client = Client()
    client.force_login(User.objects.create_user("staff", is_staff=True))

    assert client.get(url).status_code == 200
