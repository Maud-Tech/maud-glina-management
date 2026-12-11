from datetime import date, timedelta

import pytest

from maud.modules.transactions.domain.ticket import validate_processing_transition
from maud.shared.errors import DomainError

TODAY = date(2026, 12, 11)


def test_first_processing_state_must_be_open() -> None:
    with pytest.raises(DomainError) as error:
        validate_processing_transition(
            current_date=None,
            current_status=None,
            target_date=TODAY,
            target_status="CLOSED",
        )
    assert error.value.code == "processing_transition_invalid"


def test_closed_day_can_open_exactly_the_next_day() -> None:
    validate_processing_transition(
        current_date=TODAY,
        current_status="CLOSED",
        target_date=TODAY + timedelta(days=1),
        target_status="OPEN",
    )
