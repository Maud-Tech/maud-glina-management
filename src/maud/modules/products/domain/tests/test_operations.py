from datetime import date

import pytest

from maud.modules.products.domain.operations import OperationBlocker, operation_blockers
from maud.modules.products.domain.policy import PolicyStatus
from maud.modules.products.domain.product import ProductStatus

TODAY = date(2026, 12, 1)
READY = {
    "product_status": ProductStatus.ACTIVE,
    "policy_status": PolicyStatus.ACTIVE,
    "policy_from": date(2026, 1, 1),
    "policy_until": date(2027, 1, 1),
    "has_mandate_in_force": True,
    "on": TODAY,
    "has_active_account": True,
    "has_insurer_fee": True,
}


def test_active_product_with_policy_and_mandate_in_force_accepts() -> None:
    assert operation_blockers(**READY) == ()  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("changes", "blocker"),
    [
        ({"product_status": ProductStatus.INACTIVE}, OperationBlocker.PRODUCT_NOT_ACTIVE),
        ({"product_status": ProductStatus.CLOSED}, OperationBlocker.PRODUCT_NOT_ACTIVE),
        ({"policy_status": None, "policy_from": None}, OperationBlocker.POLICY_MISSING),
        ({"policy_status": PolicyStatus.EXPIRED}, OperationBlocker.POLICY_EXPIRED),
        ({"policy_until": date(2026, 11, 30)}, OperationBlocker.POLICY_NOT_IN_FORCE),
        ({"policy_from": date(2026, 12, 2)}, OperationBlocker.POLICY_NOT_IN_FORCE),
        ({"has_mandate_in_force": False}, OperationBlocker.MANDATE_NOT_IN_FORCE),
        ({"has_active_account": False}, OperationBlocker.ACTIVE_ACCOUNT_MISSING),
        ({"has_insurer_fee": False}, OperationBlocker.INSURER_FEE_MISSING),
    ],
)
def test_each_gap_blocks_new_operations(changes: dict[str, object], blocker: str) -> None:
    assert operation_blockers(**{**READY, **changes}) == (blocker,)  # type: ignore[arg-type]


def test_last_day_of_the_policy_still_accepts() -> None:
    assert operation_blockers(**{**READY, "policy_until": TODAY}) == ()  # type: ignore[arg-type]


def test_account_and_insurer_fee_only_count_for_an_active_policy() -> None:
    no_policy = {**READY, "policy_status": None, "policy_from": None, "has_active_account": False}

    assert operation_blockers(**no_policy) == (OperationBlocker.POLICY_MISSING,)  # type: ignore[arg-type]
