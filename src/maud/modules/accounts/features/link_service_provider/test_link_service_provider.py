from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest

from maud.modules.accounts.conftest import provider
from maud.modules.accounts.domain.fees import FeeTerms
from maud.modules.accounts.features.create_fee_schedule.handler import (
    CreateFeeScheduleCommand,
)
from maud.modules.accounts.features.create_fee_schedule.handler import (
    execute as create_fee,
)
from maud.modules.accounts.features.link_service_provider.handler import (
    LinkServiceProviderCommand,
    execute,
)
from maud.modules.accounts.features.list_service_providers.handler import (
    ListServiceProvidersQuery,
)
from maud.modules.accounts.features.list_service_providers.handler import (
    execute as list_providers,
)
from maud.modules.accounts.features.unlink_service_provider.handler import (
    UnlinkServiceProviderCommand,
)
from maud.modules.accounts.features.unlink_service_provider.handler import (
    execute as unlink,
)
from maud.modules.accounts.models import AccountChange, ServiceLink
from maud.modules.accounts.responses import AccountResponse, FeeScheduleResponse
from maud.modules.accounts.testing import CUSTODY_FEE, TODAY
from maud.shared.errors import ConflictError, DomainError

pytestmark = pytest.mark.django_db
MANAGER_FEE = FeeTerms(
    variable_rate_pct=Decimal("0.25"),
    rate_convention="EXPONENTIAL",
    accrual_frequency="MONTHLY",
    accrual_day_of_month=5,
)


@pytest.fixture
def manager(db: None) -> Any:
    return provider("Gestora Alfa", "MANAGER", "ADMINISTRATOR")


def link(actor: Any, who: Any, role: str, **owner: Any) -> Any:
    return execute(
        LinkServiceProviderCommand(actor_id=actor.id, provider_id=who.id, role=role, **owner)
    )


def fee(actor: Any, who: Any, days: int = 0, reason: str = "", **owner: Any) -> Any:
    return create_fee(
        CreateFeeScheduleCommand(
            actor_id=actor.id,
            effective_from=TODAY + timedelta(days=days),
            terms=MANAGER_FEE,
            provider_id=who.id,
            reason=reason,
            **owner,
        )
    )


def test_manager_linked_to_the_policy_has_its_own_fee_versions(
    actor: Any, policy: Any, manager: Any
) -> None:
    link(actor, manager, "MANAGER", policy_id=policy.id)
    insurer_fee = create_fee(
        CreateFeeScheduleCommand(
            actor_id=actor.id, policy_id=policy.id, effective_from=TODAY, terms=CUSTODY_FEE
        )
    )
    first = fee(actor, manager, policy_id=policy.id)
    second = fee(actor, manager, 31, "renegociado", policy_id=policy.id)

    assert (insurer_fee.version, first.version, second.version) == (1, 1, 2)
    assert (first.accrual_day_of_month, first.rate_convention) == (5, "EXPONENTIAL")
    rows = list_providers(ListServiceProvidersQuery(policy_id=policy.id))
    assert [(row.role, row.name) for row in rows] == [
        ("INSURER", "Seguradora Exemplo"),
        ("MANAGER", "Gestora Alfa"),
    ]
    assert rows[1].fee_in_force is not None and rows[1].fee_in_force.version == 1
    assert AccountChange.objects.filter(object_type="SERVICE_LINK").count() == 1


def test_link_needs_the_role_and_is_not_repeated(actor: Any, policy: Any, manager: Any) -> None:
    with pytest.raises(DomainError) as error:
        link(actor, manager, "CUSTODIAN", policy_id=policy.id)
    assert error.value.code == "provider_role_missing"

    link(actor, manager, "MANAGER", policy_id=policy.id)
    with pytest.raises(ConflictError) as conflict:
        link(actor, manager, "MANAGER", policy_id=policy.id)
    assert conflict.value.code == "service_link_exists"

    link(actor, manager, "ADMINISTRATOR", policy_id=policy.id)
    assert ServiceLink.objects.count() == 2


def test_custodian_of_the_account_is_not_linked_again(
    actor: Any, account: AccountResponse, custodian: Any
) -> None:
    with pytest.raises(ConflictError) as error:
        link(actor, custodian, "CUSTODIAN", account_id=account.id)
    assert error.value.code == "service_link_exists"


def test_fee_only_for_providers_linked_to_the_owner(
    actor: Any, policy: Any, account: AccountResponse, manager: Any
) -> None:
    with pytest.raises(DomainError) as error:
        fee(actor, manager, policy_id=policy.id)
    assert error.value.code == "fee_provider_not_linked"

    link(actor, manager, "MANAGER", account_id=account.id)
    on_account = fee(actor, manager, account_id=account.id)
    with pytest.raises(DomainError) as error:
        fee(actor, manager, policy_id=policy.id)

    assert (on_account.account_id, on_account.currency) == (account.id, "USD")
    assert error.value.code == "fee_provider_not_linked"


def test_unlinked_provider_gets_no_new_fee_but_keeps_history(
    actor: Any, policy: Any, manager: Any
) -> None:
    linked = link(actor, manager, "MANAGER", policy_id=policy.id)
    fee(actor, manager, policy_id=policy.id)

    with pytest.raises(DomainError) as error:
        unlink(
            UnlinkServiceProviderCommand(
                actor_id=actor.id, link_id=linked.id, exit_date=TODAY + timedelta(days=1)
            )
        )
    assert error.value.code == "service_link_exit_date_invalid"
    unlink(
        UnlinkServiceProviderCommand(
            actor_id=actor.id, link_id=linked.id, exit_date=TODAY, reason="saiu"
        )
    )

    with pytest.raises(DomainError) as error:
        fee(actor, manager, 31, "renegociado", policy_id=policy.id)
    assert error.value.code == "fee_provider_not_linked"
    with pytest.raises(DomainError) as error:
        unlink(UnlinkServiceProviderCommand(actor_id=actor.id, link_id=linked.id, exit_date=TODAY))
    assert error.value.code == "service_link_ended"
    ended = AccountChange.objects.get(action="ENDED")
    assert (ended.reason, ended.changes["role"]) == ("saiu", ["MANAGER", None])
    assert ended.changes["exit_date"] == [None, TODAY.isoformat()]
    assert ServiceLink.objects.get().exit_date == TODAY
    assert len(list_providers(ListServiceProvidersQuery(policy_id=policy.id))) == 1


def test_broker_fee_does_not_count_for_activation(
    actor: Any, account: AccountResponse, broker: Any, custodian_fee: FeeScheduleResponse
) -> None:
    link(actor, broker, "BROKER", account_id=account.id)
    broker_fee = fee(actor, broker, account_id=account.id)

    rows = list_providers(ListServiceProvidersQuery(account_id=account.id))
    assert [(row.role, row.fee_in_force.version if row.fee_in_force else None) for row in rows] == [
        ("CUSTODIAN", 1),
        ("BROKER", 1),
    ]
    assert broker_fee.provider_id == broker.id
