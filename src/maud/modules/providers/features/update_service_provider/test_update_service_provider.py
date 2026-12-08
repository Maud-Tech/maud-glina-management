from typing import Any

import pytest

from maud.modules.providers.features.archive_service_provider.handler import (
    ArchiveServiceProviderCommand,
)
from maud.modules.providers.features.archive_service_provider.handler import (
    execute as archive,
)
from maud.modules.providers.features.register_service_provider.handler import (
    RegisterServiceProviderCommand,
)
from maud.modules.providers.features.register_service_provider.handler import (
    execute as register,
)
from maud.modules.providers.features.update_service_provider.handler import (
    UpdateServiceProviderCommand,
    execute,
)
from maud.modules.providers.models import ProviderChange
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db


def test_role_change_is_recorded_with_reason(actor: Any, bank: Any) -> None:
    provider = register(
        RegisterServiceProviderCommand(actor_id=actor.id, entity_id=bank.id, roles=("CUSTODIAN",))
    )

    updated = execute(
        UpdateServiceProviderCommand(
            actor_id=actor.id,
            provider_id=provider.id,
            roles=("CUSTODIAN", "BROKER"),
            reason="também executa",
        )
    )

    assert updated.roles == ["BROKER", "CUSTODIAN"]
    change = ProviderChange.objects.get(action="UPDATED")
    assert change.changes == {"roles": [["CUSTODIAN"], ["BROKER", "CUSTODIAN"]]}
    assert change.reason == "também executa"


def test_archived_provider_does_not_change_and_is_archived_once(actor: Any, bank: Any) -> None:
    provider = register(
        RegisterServiceProviderCommand(actor_id=actor.id, entity_id=bank.id, roles=("CUSTODIAN",))
    )
    archived = archive(ArchiveServiceProviderCommand(actor_id=actor.id, provider_id=provider.id))

    assert archived.archived_at is not None
    with pytest.raises(DomainError) as error:
        execute(
            UpdateServiceProviderCommand(
                actor_id=actor.id, provider_id=provider.id, roles=("BROKER",)
            )
        )
    assert error.value.code == "provider_archived"
    with pytest.raises(DomainError) as error:
        archive(ArchiveServiceProviderCommand(actor_id=actor.id, provider_id=provider.id))
    assert error.value.code == "provider_archived"


def test_structurer_role_is_refused_while_another_company_has_it(
    actor: Any, bank: Any, insurer: Any
) -> None:
    owner = register(
        RegisterServiceProviderCommand(actor_id=actor.id, entity_id=bank.id, roles=("STRUCTURER",))
    )
    other = register(
        RegisterServiceProviderCommand(actor_id=actor.id, entity_id=insurer.id, roles=("INSURER",))
    )
    same = execute(
        UpdateServiceProviderCommand(
            actor_id=actor.id, provider_id=owner.id, roles=("STRUCTURER",), notes="dona"
        )
    )

    with pytest.raises(DomainError) as error:
        execute(
            UpdateServiceProviderCommand(
                actor_id=actor.id, provider_id=other.id, roles=("INSURER", "STRUCTURER")
            )
        )

    assert same.notes == "dona"
    assert error.value.code == "provider_structurer_taken"
