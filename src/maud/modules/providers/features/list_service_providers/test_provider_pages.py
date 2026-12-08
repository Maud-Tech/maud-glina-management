from typing import Any

import pytest
from django.contrib.auth.models import Permission
from django.test import Client

from maud.modules.providers.models import ServiceProvider

pytestmark = pytest.mark.django_db


def viewer(client: Client, django_user_model: Any) -> None:
    user = django_user_model.objects.create_user("consulta", password="x")
    user.user_permissions.add(Permission.objects.get(codename="view_serviceprovider"))
    client.force_login(user)


def test_provider_pages_require_login(client: Client) -> None:
    response = client.get("/providers/")

    assert response.status_code == 302
    assert response["Location"].startswith("/login/")


def test_new_provider_offers_only_companies_not_yet_providers(
    admin_client: Client, bank: Any, insurer: Any, person: Any
) -> None:
    ServiceProvider.objects.create(entity=insurer, roles=["INSURER"])

    page = admin_client.get("/providers/new/").content.decode()

    assert "Banco Custódia" in page
    assert "Seguradora Exemplo" not in page
    assert "Pessoa Exemplo" not in page


def test_provider_is_registered_by_the_page_and_filtered_by_role(
    admin_client: Client, bank: Any
) -> None:
    response = admin_client.post(
        "/providers/new/",
        {"entity_id": str(bank.id), "roles": ["CUSTODIAN"], "swift_bic": "chasus33"},
    )

    assert response["Location"] == "/providers/"
    assert ServiceProvider.objects.get().swift_bic == "CHASUS33"
    assert (
        "Banco Custódia" in admin_client.get("/providers/", {"role": "CUSTODIAN"}).content.decode()
    )
    assert (
        "Banco Custódia" not in admin_client.get("/providers/", {"role": "BROKER"}).content.decode()
    )


def test_missing_role_shows_the_error_and_keeps_the_values(admin_client: Client, bank: Any) -> None:
    response = admin_client.post(
        "/providers/new/", {"entity_id": str(bank.id), "swift_bic": "CHASUS33"}
    )

    assert response.status_code == 422
    assert "Escolha pelo menos um papel" in response.content.decode()
    assert 'value="CHASUS33"' in response.content.decode()


def test_archived_provider_leaves_the_list_and_opens_read_only(
    admin_client: Client, bank: Any
) -> None:
    provider = ServiceProvider.objects.create(entity=bank, roles=["CUSTODIAN"])

    admin_client.post(f"/providers/{provider.id}/archive/", {"reason": "contrato encerrado"})
    page = admin_client.get(f"/providers/{provider.id}/").content.decode()

    assert "Banco Custódia" not in admin_client.get("/providers/").content.decode()
    assert "Prestador arquivado" in page
    assert "Salvar prestador" not in page


def test_viewer_cannot_change_a_provider(client: Client, django_user_model: Any, bank: Any) -> None:
    provider = ServiceProvider.objects.create(entity=bank, roles=["CUSTODIAN"])
    viewer(client, django_user_model)

    assert client.get(f"/providers/{provider.id}/").status_code == 200
    assert client.post(f"/providers/{provider.id}/", {"roles": ["BROKER"]}).status_code == 403
    assert client.post(f"/providers/{provider.id}/archive/").status_code == 403


def test_new_provider_can_come_with_the_role_and_return_to_where_it_came_from(
    admin_client: Client, bank: Any
) -> None:
    url = "/providers/new/?role=STRUCTURER&next=/products/x/providers/"

    page = admin_client.get(url).content.decode()
    saved = admin_client.post(url, {"entity_id": str(bank.id), "roles": ["STRUCTURER"]})
    outside = admin_client.get("/providers/new/?next=https://exemplo.com/").content.decode()

    assert 'value="STRUCTURER" checked' in page
    assert 'href="/products/x/providers/"' in page
    assert saved["Location"] == "/products/x/providers/"
    assert "https://exemplo.com/" not in outside
