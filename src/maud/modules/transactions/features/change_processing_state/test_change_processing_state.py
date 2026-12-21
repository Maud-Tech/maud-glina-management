from datetime import timedelta

import pytest

from maud.modules.transactions.features.change_processing_state import handler
from maud.modules.transactions.features.change_processing_state.handler import (
    ChangeProcessingStateCommand,
    execute,
)
from maud.modules.transactions.models import PolicyProcessingState
from maud.modules.transactions.tests.factories import TODAY, create_setup
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db


def command(setup: object, status: str, day_offset: int = 0) -> ChangeProcessingStateCommand:
    return ChangeProcessingStateCommand(
        actor_id=setup.actor.id,  # type: ignore[attr-defined]
        policy_id=setup.policy.id,  # type: ignore[attr-defined]
        processing_date=TODAY + timedelta(days=day_offset),
        status=status,
    )


def test_open_processing_day_can_be_closed() -> None:
    setup = create_setup()
    execute(command(setup, "OPEN"))

    result = execute(command(setup, "CLOSED"))

    assert result.status == "CLOSED"
    assert PolicyProcessingState.objects.count() == 1


def test_opening_requests_preliminary_policy_price(monkeypatch: pytest.MonkeyPatch) -> None:
    setup = create_setup()
    opened: list[tuple[object, object]] = []
    monkeypatch.setattr(
        handler,
        "open_preliminary_policy_price",
        lambda policy_id, reference_date: opened.append((policy_id, reference_date)),
    )

    execute(command(setup, "OPEN"))

    assert opened == [(setup.policy.id, TODAY)]


def test_next_processing_day_opens_after_previous_day_is_closed() -> None:
    setup = create_setup()
    execute(command(setup, "OPEN"))
    execute(command(setup, "CLOSED"))

    result = execute(command(setup, "OPEN", day_offset=1))

    assert result.processing_date == TODAY + timedelta(days=1)
    assert result.status == "OPEN"
    assert PolicyProcessingState.objects.count() == 1


def test_processing_date_cannot_skip_a_day() -> None:
    setup = create_setup()
    execute(command(setup, "OPEN"))
    execute(command(setup, "CLOSED"))

    with pytest.raises(DomainError) as error:
        execute(command(setup, "OPEN", day_offset=2))

    assert error.value.code == "processing_transition_invalid"
