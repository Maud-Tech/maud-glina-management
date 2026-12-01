from dataclasses import replace
from datetime import date

import pytest

from maud.modules.accounts.domain.pendencies import (
    Pendency,
    PolicyRegistration,
    registration_pendencies,
)

TODAY = date(2026, 12, 1)
COMPLETE = PolicyRegistration(
    expired=False,
    effective_until=date(2027, 12, 1),
    has_policy_contract=True,
    has_mandate_in_force=True,
    has_insurer_fee=True,
    active_accounts=1,
    draft_accounts=0,
)


def test_complete_registration_has_no_pendency() -> None:
    assert registration_pendencies(COMPLETE, TODAY) == ()


@pytest.mark.parametrize(
    ("changes", "pendency"),
    [
        ({"effective_until": date(2026, 11, 30)}, Pendency.POLICY_PAST_END_DATE),
        ({"has_policy_contract": False}, Pendency.POLICY_CONTRACT_MISSING),
        ({"has_mandate_in_force": False}, Pendency.MANDATE_NOT_IN_FORCE),
        ({"has_insurer_fee": False}, Pendency.INSURER_FEE_MISSING),
        ({"active_accounts": 0}, Pendency.ACTIVE_ACCOUNT_MISSING),
        ({"draft_accounts": 2}, Pendency.ACCOUNT_IN_DRAFT),
    ],
)
def test_each_gap_is_a_pendency(changes: dict[str, object], pendency: Pendency) -> None:
    registration = replace(COMPLETE, **changes)  # type: ignore[arg-type]
    assert registration_pendencies(registration, TODAY) == (pendency,)


def test_expired_policy_has_nothing_pending() -> None:
    empty = replace(COMPLETE, expired=True, has_policy_contract=False, active_accounts=0)
    assert registration_pendencies(empty, TODAY) == ()
