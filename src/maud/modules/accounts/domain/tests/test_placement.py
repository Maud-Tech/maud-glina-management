"""Onde cada papel é gravado (ADR 0014)."""

import pytest

from maud.modules.accounts.domain.placement import POLICY_SLOTS, check_link_place
from maud.shared.errors import DomainError


@pytest.mark.parametrize("role", ["SECURITIZER", "ASSET_MANAGER", "STRUCTURER", "ADMINISTRATOR"])
def test_policy_roles_are_linked_to_the_policy(role: str) -> None:
    check_link_place(role)


@pytest.mark.parametrize("role", ["INSURER", "CUSTODIAN", "BROKER"])
def test_roles_kept_in_policy_or_account_fields_are_not_links(role: str) -> None:
    with pytest.raises(DomainError) as error:
        check_link_place(role)
    assert error.value.code == "provider_role_wrong_place"


def test_policy_slots_are_securitizer_asset_manager_and_structurer() -> None:
    assert POLICY_SLOTS == ("SECURITIZER", "ASSET_MANAGER", "STRUCTURER")
