"""A tela do extrato mostra o evento do ativo no reconhecimento e na liquidação."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps
from django.urls import reverse

from maud.modules.positions.models import AssetEventEffect
from maud.modules.positions.tests.factories import create_closing
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup() -> Any:
    """Um dividendo com as duas etapas no mesmo fechamento."""
    setup = create_setup()
    closing = create_closing(setup, TODAY, nav="10000", shares="100", unit_price="100")
    event = apps.get_model("assets", "AssetEvent").objects.create(
        asset=setup.asset,
        event_type="DIVIDEND",
        event_status="SETTLED",
        event_date=TODAY - timedelta(days=1),
        effective_settlement_date=TODAY,
        gross_amount_per_unit=Decimal("2"),
        currency_id="USD",
    )
    for stage in AssetEventEffect.Stage.values:
        AssetEventEffect.objects.create(
            closing=closing,
            event=event,
            economic_id=event.economic_id,
            account=setup.account,
            asset=setup.asset,
            stage=stage,
            effect_date=TODAY,
            currency="USD",
            eligible_quantity=Decimal("100"),
            amount=Decimal("200"),
        )
    return setup


@pytest.mark.parametrize("movement", ["", "ASSET_EVENT"])
def test_statement_page_shows_every_stage_of_an_asset_event(
    admin_client: Any, setup: Any, movement: str
) -> None:
    response = admin_client.get(
        reverse("positions_statement"), {"policy": setup.policy.id, "type": movement}
    )

    assert response.status_code == 200
    rows = response.context["rows"]
    assert [(row["stage"], row["type"]) for row in rows] == [
        ("Reconhecimento", "Evento do ativo"),
        ("Liquidação", "Evento do ativo"),
    ]
    assert response.context["ticket_type"] == movement


def test_statement_page_filter_by_other_movement_hides_asset_events(
    admin_client: Any, setup: Any
) -> None:
    response = admin_client.get(
        reverse("positions_statement"), {"policy": setup.policy.id, "type": "BUY"}
    )

    assert response.status_code == 200
    assert response.context["rows"] == []
