"""Garantir prestador: cria com os papéis ou acrescenta só os que faltam."""

from typing import Any

import pytest
from django.apps import apps
from django.contrib.auth.models import User

from maud.modules.providers.features.ensure_service_provider.handler import (
    EnsureServiceProviderCommand,
    execute,
)
from maud.modules.providers.models import ServiceProvider

pytestmark = pytest.mark.django_db


@pytest.fixture
def company() -> Any:
    """A empresa é do entities: entra pelo `apps.get_model`, como nos outros testes do módulo."""
    return apps.get_model("entities", "Entity").objects.create(
        entity_kind="COMPANY", display_name="Banco"
    )


@pytest.fixture
def actor() -> int:
    return int(User.objects.create_user("operator").pk)


def test_company_without_provider_is_registered_with_roles(company: Any, actor: int) -> None:
    done = execute(EnsureServiceProviderCommand(actor, company.pk, ("CUSTODIAN",)))

    assert done.created
    assert ServiceProvider.objects.get(pk=done.id).roles == ["CUSTODIAN"]


def test_only_missing_roles_are_added_and_bic_is_kept(company: Any, actor: int) -> None:
    provider = ServiceProvider.objects.create(
        entity=company, roles=["INSURER"], swift_bic="ABCDUS33"
    )

    done = execute(EnsureServiceProviderCommand(actor, company.pk, ("CUSTODIAN", "INSURER")))

    provider.refresh_from_db()
    assert not done.created and done.added_roles == ("CUSTODIAN",)
    assert sorted(provider.roles) == ["CUSTODIAN", "INSURER"]
    assert provider.swift_bic == "ABCDUS33"
