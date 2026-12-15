from datetime import timedelta
from typing import Any

import pytest
from django.urls import reverse

from maud.modules.positions.models import ProcessingRun
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def test_policy_detail_shows_only_its_ten_most_recent_runs(admin_client: Any) -> None:
    setup = create_setup()
    for index in range(12):
        ProcessingRun.objects.create(
            policy=setup.policy,
            mode="NORMAL",
            start_date=TODAY + timedelta(days=index),
            target_date=TODAY + timedelta(days=index),
            status="COMPLETED",
            created_by=setup.actor,
        )

    response = admin_client.get(reverse("positions_daily_processing"), {"policy": setup.policy.id})

    recent = response.context["recent_runs"]
    assert len(recent) == 10
    assert [item.start_date for item in recent] == [
        TODAY + timedelta(days=index) for index in range(11, 1, -1)
    ]
    assert "Histórico recente" in response.content.decode()
