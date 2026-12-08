"""Trocar o prestador de um papel da apólice: encerra o atual e vincula o novo (ADR 0014)."""

from datetime import date
from typing import Any

import pytest
from django.test import Client

from maud.modules.accounts.conftest import provider
from maud.modules.accounts.features.link_service_provider.handler import (
    LinkServiceProviderCommand,
)
from maud.modules.accounts.features.link_service_provider.handler import execute as link
from maud.modules.accounts.features.replace_service_provider.handler import (
    ReplaceServiceProviderCommand,
    execute,
)
from maud.modules.accounts.models import PolicyProvider
from maud.modules.accounts.testing import TODAY
from maud.shared.errors import ConflictError, DomainError
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


@pytest.fixture
def manager_link(actor: Any, policy: Any) -> Any:
    alfa = provider("Gestora Alfa", "ASSET_MANAGER")
    result = link(
        LinkServiceProviderCommand(
            actor_id=actor.id, provider_id=alfa.id, role="ASSET_MANAGER", policy_id=policy.id
        )
    )
    return PolicyProvider.objects.get(pk=result.id)


def replace(actor: Any, link_id: Any, provider_id: Any, exit_date: date = TODAY) -> Any:
    return execute(
        ReplaceServiceProviderCommand(
            actor_id=actor.id,
            link_id=link_id,
            provider_id=provider_id,
            exit_date=exit_date,
            reason="troca de gestora",
        )
    )


def test_replace_ends_the_current_and_links_the_new_in_the_same_role(
    actor: Any, manager_link: Any
) -> None:
    beta = provider("Gestora Beta", "ASSET_MANAGER")

    result = replace(actor, manager_link.id, beta.id)

    manager_link.refresh_from_db()
    new = PolicyProvider.objects.get(pk=result.id)
    assert manager_link.exit_date == TODAY and manager_link.ended_at is not None
    assert (new.provider_id, new.role, new.policy_id) == (
        beta.id,
        "ASSET_MANAGER",
        manager_link.policy_id,
    )
    assert new.ended_at is None


def test_replace_by_the_same_provider_is_refused(actor: Any, manager_link: Any) -> None:
    with pytest.raises(ConflictError) as refused:
        replace(actor, manager_link.id, manager_link.provider_id)

    assert refused.value.code == "service_link_exists"


def test_replace_with_future_exit_date_changes_nothing(actor: Any, manager_link: Any) -> None:
    beta = provider("Gestora Beta", "ASSET_MANAGER")

    with pytest.raises(DomainError) as refused:
        replace(actor, manager_link.id, beta.id, exit_date=date(2026, 12, 2))

    assert refused.value.code == "service_link_exit_date_invalid"
    assert PolicyProvider.objects.get().provider_id == manager_link.provider_id


def test_replace_needs_a_provider_with_the_role(actor: Any, manager_link: Any) -> None:
    custodian = provider("Banco Custódia", "CUSTODIAN")

    with pytest.raises(DomainError):
        replace(actor, manager_link.id, custodian.id)

    assert PolicyProvider.objects.filter(ended_at__isnull=True).count() == 1


def test_replace_by_the_providers_tab_goes_to_the_new_fee(
    admin_client: Client, policy: Any, manager_link: Any
) -> None:
    beta = provider("Gestora Beta", "ASSET_MANAGER")
    url = f"/products/{policy.product_id}/accounts/links/{manager_link.id}/replace/"

    missing = admin_client.post(url, {"provider_id": str(beta.id)})
    response = admin_client.post(
        url, {"provider_id": str(beta.id), "exit_date": TODAY.isoformat(), "reason": "troca"}
    )

    tab = f"/products/{policy.product_id}/providers/"
    fee = f"/products/{policy.product_id}/accounts/fees/new/?provider={beta.id}&from=providers"
    assert missing["Location"] == tab
    assert response["Location"] == fee
    assert PolicyProvider.objects.get(ended_at__isnull=True).provider_id == beta.id


def test_replace_by_the_api(api: ApiClient, manager_link: Any) -> None:
    beta = provider("Gestora Beta", "ASSET_MANAGER")
    body = {"provider_id": str(beta.id), "exit_date": TODAY.isoformat()}

    response = api.post(f"/service-links/{manager_link.id}/replace", body)
    gamma = provider("Gestora Gama", "ASSET_MANAGER")
    again = api.post(
        f"/service-links/{manager_link.id}/replace",
        {**body, "provider_id": str(gamma.id)},
        idempotency_key="outro",
    )

    assert response.status_code == 201
    assert response.json()["provider_name"] == "Gestora Beta"
    assert (again.status_code, again.json()["code"]) == (422, "service_link_ended")
