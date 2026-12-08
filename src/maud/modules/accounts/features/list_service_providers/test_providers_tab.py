"""Aba Prestadores e custos: todos os papéis num lugar só, gravados cada um no seu (ADR 0014)."""

from typing import Any

import pytest
from django.test import Client

from maud.modules.accounts.conftest import provider
from maud.modules.accounts.responses import AccountResponse, FeeScheduleResponse

pytestmark = pytest.mark.django_db


def tab(policy: Any) -> str:
    return f"/products/{policy.product_id}/providers/"


def test_tab_shows_every_policy_role_and_what_is_missing(admin_client: Client, policy: Any) -> None:
    page = admin_client.get(tab(policy)).content.decode()

    for label in ("Seguradora", "Securitizadora", "Gestora de recursos", "Estruturadora"):
        assert f'<span class="role">{label}</span>' in page
    assert "Seguradora Exemplo" in page
    assert page.count("<b>Não informada</b>") == 2
    assert "<b>Não configurada</b>" in page
    assert (
        f"/providers/new/?role=STRUCTURER&amp;next=/products/{policy.product_id}/providers/" in page
    )
    assert "Securitizadora, Gestora de recursos, Estruturadora não informadas." in page
    assert 'data-dialog="add-ASSET_MANAGER"' in page


def test_linked_role_offers_change_and_remove(admin_client: Client, policy: Any) -> None:
    manager = provider("Gestora Alfa", "ASSET_MANAGER")
    admin_client.post(
        f"/products/{policy.product_id}/accounts/links/", {"choice": f"{manager.id}:ASSET_MANAGER"}
    )

    page = admin_client.get(tab(policy)).content.decode()

    assert "<b>Gestora Alfa</b>" in page
    assert 'data-dialog="add-ASSET_MANAGER"' not in page
    assert page.count("<b>Não informada</b>") == 1
    assert "/accounts/links/" in page and "/replace/" in page


def test_each_account_shows_its_custodian_and_fee(
    admin_client: Client,
    policy: Any,
    account: AccountResponse,
    custodian_fee: FeeScheduleResponse,
) -> None:
    page = admin_client.get(tab(policy)).content.decode()

    assert "<h2>Conta CUST-001</h2>" in page
    assert "<b>Banco Custódia</b>" in page
    assert '<span class="role">Corretora</span>' in page
    assert "Nova versão do custo" in page


def test_tab_needs_permission(client: Client, django_user_model: Any, policy: Any) -> None:
    client.force_login(django_user_model.objects.create_user("sem-acesso", password="x"))

    assert client.get(tab(policy)).status_code == 403


def test_tab_is_in_the_product_navigation(admin_client: Client, policy: Any) -> None:
    page = admin_client.get(f"/products/{policy.product_id}/").content.decode()

    assert f'href="{tab(policy)}"' in page and "Prestadores e custos" in page


def test_structurer_is_the_owner_company_and_only_takes_a_fee(
    admin_client: Client, policy: Any
) -> None:
    owner = provider("Glina Tecnologia", "STRUCTURER")
    provider("Outra Empresa", "ASSET_MANAGER")
    page = admin_client.get(tab(policy)).content.decode()

    started = admin_client.post(
        f"/products/{policy.product_id}/accounts/links/?from=providers",
        {"choice": f"{owner.id}:STRUCTURER"},
    )
    after = admin_client.get(tab(policy)).content.decode()

    assert "<b>Glina Tecnologia</b>" in page
    assert f'name="choice" value="{owner.id}:STRUCTURER"' in page
    assert 'data-dialog="add-STRUCTURER"' not in page
    fee = f"/products/{policy.product_id}/accounts/fees/new/?provider={owner.id}&from=providers"
    assert started["Location"] == fee
    assert "<b>Glina Tecnologia</b>" in after and "Cadastrar custo" in after

    assert 'data-dialog="replace-' not in after and 'data-dialog="unlink-' not in after
