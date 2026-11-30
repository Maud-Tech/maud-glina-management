from typing import Any

import pytest

from maud.modules.providers.api import ensure_insurer_role, provider_view
from maud.modules.providers.features.archive_service_provider.handler import (
    ArchiveServiceProviderCommand,
)
from maud.modules.providers.features.archive_service_provider.handler import (
    execute as archive,
)
from maud.modules.providers.features.list_service_providers.handler import (
    ListServiceProvidersQuery,
    execute,
)
from maud.modules.providers.features.register_service_provider.handler import (
    RegisterServiceProviderCommand,
)
from maud.modules.providers.features.register_service_provider.handler import (
    execute as register,
)
from maud.modules.providers.models import ProviderChange
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db


def test_list_filters_by_role_and_name_and_hides_archived(
    actor: Any, bank: Any, insurer: Any
) -> None:
    custodian = register(
        RegisterServiceProviderCommand(actor_id=actor.id, entity_id=bank.id, roles=("CUSTODIAN",))
    )
    register(
        RegisterServiceProviderCommand(actor_id=actor.id, entity_id=insurer.id, roles=("INSURER",))
    )

    assert [p.name for p in execute(ListServiceProvidersQuery(role="custodian"))] == [
        "Banco Custódia"
    ]
    assert [p.name for p in execute(ListServiceProvidersQuery(search="segur"))] == [
        "Seguradora Exemplo"
    ]
    archive(ArchiveServiceProviderCommand(actor_id=actor.id, provider_id=custodian.id))
    assert [p.name for p in execute(ListServiceProvidersQuery())] == ["Seguradora Exemplo"]
    assert len(execute(ListServiceProvidersQuery(include_archived=True))) == 2


def test_insurer_of_a_policy_becomes_provider_or_gains_the_role(
    actor: Any, bank: Any, insurer: Any
) -> None:
    created = ensure_insurer_role(insurer.id, actor.id)
    existing = register(
        RegisterServiceProviderCommand(actor_id=actor.id, entity_id=bank.id, roles=("CUSTODIAN",))
    )

    again = ensure_insurer_role(insurer.id, actor.id)
    gained = ensure_insurer_role(bank.id, actor.id)

    assert again == created
    assert provider_view(created).roles == ("INSURER",)  # type: ignore[union-attr]
    assert provider_view(gained).roles == ("CUSTODIAN", "INSURER")  # type: ignore[union-attr]
    assert gained == existing.id
    assert ProviderChange.objects.filter(provider_id=created).count() == 1


def test_archived_insurer_is_refused(actor: Any, insurer: Any) -> None:
    provider_id = ensure_insurer_role(insurer.id, actor.id)
    archive(ArchiveServiceProviderCommand(actor_id=actor.id, provider_id=provider_id))

    with pytest.raises(DomainError) as error:
        ensure_insurer_role(insurer.id, actor.id)

    assert error.value.code == "provider_archived"
