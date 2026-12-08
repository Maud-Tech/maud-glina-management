from typing import Any

import pytest

from maud.modules.providers.features.register_service_provider.handler import (
    RegisterServiceProviderCommand,
    execute,
)
from maud.modules.providers.models import ProviderChange, ServiceProvider
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db


def register(actor: Any, entity: Any, roles: tuple[str, ...] = ("CUSTODIAN",), **kw: Any) -> Any:
    return execute(
        RegisterServiceProviderCommand(actor_id=actor.id, entity_id=entity.id, roles=roles, **kw)
    )


def test_company_is_registered_with_roles_and_history(actor: Any, bank: Any) -> None:
    provider = register(actor, bank, ("custodian", "BROKER"), swift_bic="chasus33")

    assert (provider.name, provider.roles, provider.swift_bic) == (
        "Banco Custódia",
        ["BROKER", "CUSTODIAN"],
        "CHASUS33",
    )
    change = ProviderChange.objects.get()
    assert change.action == "CREATED"
    assert change.changes["roles"] == [None, ["BROKER", "CUSTODIAN"]]


def test_person_cannot_be_provider(actor: Any, person: Any) -> None:
    with pytest.raises(DomainError) as error:
        register(actor, person)
    assert error.value.code == "provider_must_be_company"


def test_same_company_is_registered_once(actor: Any, bank: Any) -> None:
    register(actor, bank)

    with pytest.raises(DomainError) as error:
        register(actor, bank, ("BROKER",))

    assert error.value.code == "provider_already_registered"
    assert ServiceProvider.objects.count() == 1


def test_only_one_company_is_the_structurer(actor: Any, bank: Any, insurer: Any) -> None:
    register(actor, bank, ("STRUCTURER",))

    with pytest.raises(DomainError) as error:
        register(actor, insurer, ("STRUCTURER",))

    assert error.value.code == "provider_structurer_taken"
    assert ServiceProvider.objects.count() == 1
