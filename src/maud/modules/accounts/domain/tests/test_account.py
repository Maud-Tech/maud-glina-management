from dataclasses import replace
from datetime import date

import pytest

from maud.modules.accounts.domain.account import (
    AccountStatus,
    AccountTerms,
    check_broker,
    check_identity_change,
    check_status_change,
    check_within_policy,
    validate_account,
)
from maud.shared.errors import DomainError

TERMS = AccountTerms(external_id="  CUST-1 ", effective_from=date(2026, 12, 1))


def code_of(call: object) -> str:
    with pytest.raises(DomainError) as error:
        call()  # type: ignore[operator]
    return error.value.code


def test_account_terms_are_trimmed() -> None:
    assert validate_account(TERMS).external_id == "CUST-1"


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"external_id": " "}, "account_external_id_required"),
        ({"external_id": "x" * 101}, "account_external_id_too_long"),
        ({"order_channel": "FAX"}, "account_option_unknown"),
        ({"effective_until": date(2026, 12, 1)}, "account_dates_invalid"),
    ],
)
def test_invalid_terms_are_rejected(changes: dict[str, object], code: str) -> None:
    assert code_of(lambda: validate_account(replace(TERMS, **changes))) == code  # type: ignore[arg-type]


def test_broker_is_required_when_broker_executes() -> None:
    check_broker("CUSTODIAN", has_broker=False)
    assert code_of(lambda: check_broker("BROKER", has_broker=False)) == "account_broker_required"


@pytest.mark.parametrize(
    ("start", "end"),
    [(date(2026, 1, 1), None), (date(2026, 12, 1), date(2028, 1, 1))],
)
def test_account_must_fit_inside_policy_validity(start: date, end: date | None) -> None:
    assert (
        code_of(lambda: check_within_policy(start, end, date(2026, 11, 1), date(2027, 12, 31)))
        == "account_outside_policy_validity"
    )


def test_account_without_end_lasts_until_the_policy_ends() -> None:
    check_within_policy(date(2026, 12, 1), None, date(2026, 11, 1), date(2027, 12, 31))
    check_within_policy(date(2026, 12, 1), None, date(2026, 11, 1), None)


def test_custodian_and_number_lock_after_draft() -> None:
    check_identity_change(AccountStatus.DRAFT, custodian_changed=True, external_changed=True)
    assert (
        code_of(
            lambda: check_identity_change(
                AccountStatus.ACTIVE, custodian_changed=False, external_changed=True
            )
        )
        == "account_identity_locked"
    )


@pytest.mark.parametrize(
    ("current", "target", "code"),
    [
        (AccountStatus.DRAFT, AccountStatus.DRAFT, "account_status_unchanged"),
        (AccountStatus.DRAFT, AccountStatus.INACTIVE, "account_status_change_not_allowed"),
        (AccountStatus.CLOSED, AccountStatus.ACTIVE, "account_status_change_not_allowed"),
    ],
)
def test_status_transitions_follow_the_rule(
    current: AccountStatus, target: AccountStatus, code: str
) -> None:
    assert (
        code_of(
            lambda: check_status_change(current, target, policy_active=True, has_custodian_fee=True)
        )
        == code
    )


def test_activation_needs_active_policy_and_custodian_fee() -> None:
    assert (
        code_of(
            lambda: check_status_change(
                AccountStatus.DRAFT,
                AccountStatus.ACTIVE,
                policy_active=False,
                has_custodian_fee=True,
            )
        )
        == "account_policy_not_active"
    )
    assert (
        code_of(
            lambda: check_status_change(
                AccountStatus.DRAFT,
                AccountStatus.ACTIVE,
                policy_active=True,
                has_custodian_fee=False,
            )
        )
        == "account_activation_requires_custodian_fee"
    )
    check_status_change(
        AccountStatus.INACTIVE, AccountStatus.ACTIVE, policy_active=True, has_custodian_fee=True
    )
