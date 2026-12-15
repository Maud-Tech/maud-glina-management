from typing import Any

import pytest
from django.apps import apps
from django.urls import reverse

from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def test_ticket_page_only_links_to_processing_calendar(admin_client: Any) -> None:
    setup = create_setup()
    apps.get_model("transactions", "PolicyProcessingState").objects.create(
        policy=setup.policy,
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,
    )

    page = admin_client.get(
        reverse("transactions_list"), {"policy": setup.policy.id}
    ).content.decode()

    assert "Gerenciar no Processamento" in page
    assert "Fechar e processar o dia" not in page
    assert "Abrir o próximo dia" not in page
    assert "Abrir processamento" not in page
