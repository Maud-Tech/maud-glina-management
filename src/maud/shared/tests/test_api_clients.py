"""Clientes da API: chave guardada só como hash, escopo por rota, revogação (ADR 0013)."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.test import Client, override_settings

from maud.shared.api_clients import identify, issue_key, revoke
from maud.shared.errors import ConflictError, DomainError
from maud.shared.models import ApiClient
from maud.shared.testing import TEST_API_KEY

pytestmark = pytest.mark.django_db


def test_issued_key_is_recognized_with_its_scopes_and_service_user() -> None:
    client, key = issue_key("carga-inicial", ["write", "read"])

    principal = identify(key)

    assert principal is not None
    assert principal.name == "carga-inicial"
    assert principal.scopes == frozenset({"read", "write"})
    assert principal.actor_id == client.user_id
    assert client.user.get_full_name() == "API · carga-inicial"
    assert not client.user.has_usable_password()


def test_only_the_hash_of_the_key_is_stored() -> None:
    _, key = issue_key("carga-inicial", ["read"])

    stored = ApiClient.objects.get()

    assert key.startswith(f"mgk_{stored.key_prefix}_")
    assert key not in (stored.key_hash, stored.key_prefix)
    assert len(stored.key_hash) == 64


def test_altered_or_unknown_key_is_not_recognized() -> None:
    _, key = issue_key("carga-inicial", ["read"])

    assert identify(key[:-1] + ("A" if key[-1] != "A" else "B")) is None
    assert identify("mgk_000000000000_x") is None
    assert identify("mgk_broken") is None
    assert identify("anything") is None


def test_revoked_key_stops_working() -> None:
    _, key = issue_key("carga-inicial", ["read", "write"])

    revoke("carga-inicial")

    assert identify(key) is None
    assert ApiClient.objects.get().revoked_at is not None


def test_env_key_is_read_only() -> None:
    with override_settings(MAUD_API_KEYS=[TEST_API_KEY]):
        principal = identify(TEST_API_KEY)

    assert principal is not None
    assert principal.scopes == frozenset({"read"})
    assert principal.actor_id is None


@pytest.mark.parametrize(
    ("name", "scopes", "code"),
    [
        ("Carga Inicial", ["read"], "api_client_name_invalid"),
        ("ab", ["read"], "api_client_name_invalid"),
        ("carga", [], "api_client_scope_invalid"),
        ("carga", ["admin"], "api_client_scope_invalid"),
    ],
)
def test_invalid_client_is_rejected(name: str, scopes: list[str], code: str) -> None:
    with pytest.raises(DomainError) as refused:
        issue_key(name, scopes)

    assert refused.value.code == code


def test_repeated_client_name_is_rejected_with_conflict() -> None:
    issue_key("carga-inicial", ["read"])

    with pytest.raises(ConflictError) as refused:
        issue_key("carga-inicial", ["read"])

    assert refused.value.code == "api_client_name_taken"


def test_command_shows_the_key_once_and_it_works(client: Client) -> None:
    out = StringIO()

    call_command("create_api_client", "painel-bi", "--scope", "read", stdout=out)
    key = out.getvalue().strip().splitlines()[-1]

    assert client.get("/api/v1/products", headers={"X-Api-Key": key}).status_code == 200
    call_command("revoke_api_client", "painel-bi", stdout=StringIO())
    assert client.get("/api/v1/products", headers={"X-Api-Key": key}).status_code == 401


def test_read_key_on_a_write_route_is_forbidden_with_403(client: Client) -> None:
    _, key = issue_key("painel-bi", ["read"])

    response = client.post(
        "/api/v1/example/items",
        {"name": "Item"},
        content_type="application/json",
        headers={"X-Api-Key": key, "Idempotency-Key": "k-1"},
    )

    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"
