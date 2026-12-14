from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps
from django.test import Client

from maud.modules.transactions.models import (
    PolicyProcessingState,
    TransactionLeg,
    TransactionTicket,
)
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def add_policies(setup: Any, amount: int) -> None:
    Product = apps.get_model("products", "Product")
    Policy = apps.get_model("products", "Policy")
    for index in range(amount):
        product = Product.objects.create(
            code=f"2027{index:08d}",
            name=f"Product {index:03d}",
            base_currency=setup.policy.currency,
        )
        Policy.objects.create(
            product=product,
            policy_number=f"POL-{index:03d}",
            insurer_entity=setup.policy.insurer_entity,
            currency=setup.policy.currency,
            effective_from=TODAY,
        )


def add_open_ticket(setup: Any) -> None:
    PolicyProcessingState.objects.create(
        policy=setup.policy,
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,
    )
    ticket = TransactionTicket.objects.create(
        policy=setup.policy,
        transaction_type="BUY",
        operation_date=TODAY,
        settlement_date=TODAY,
        created_by=setup.actor,
        updated_by=setup.actor,
    )
    TransactionLeg.objects.create(
        ticket=ticket,
        account=setup.account,
        asset=setup.asset,
        quantity=Decimal("1"),
        quantity_origin="INFORMED",
    )


def test_processing_queue_lists_policy_indicators_and_opens_detail(admin_client: Client) -> None:
    setup = create_setup()
    add_open_ticket(setup)

    response = admin_client.get("/processing/")

    content = response.content.decode()
    assert response.status_code == 200
    assert "Fila de apólices" in content
    assert "POL-TICKET" in content
    assert "Aberto" in content
    assert "Abrir →" in content
    assert ">1</td>" in content


def test_processing_queue_filters_by_search_and_state(admin_client: Client) -> None:
    setup = create_setup()
    add_policies(setup, 2)
    add_open_ticket(setup)

    open_response = admin_client.get("/processing/?status=OPEN")
    search_response = admin_client.get("/processing/?q=POL-001")

    assert "POL-TICKET" in open_response.content.decode()
    assert "POL-000" not in open_response.content.decode()
    assert "POL-001" in search_response.content.decode()
    assert "POL-000" not in search_response.content.decode()


def test_processing_queue_paginates_policies_on_server(admin_client: Client) -> None:
    setup = create_setup()
    add_policies(setup, 51)

    first = admin_client.get("/processing/").content.decode()
    second = admin_client.get("/processing/?page=2").content.decode()

    assert "Página 1 de 2" in first
    assert "Próxima" in first
    assert "Página 2 de 2" in second
    assert "Anterior" in second
    assert "POL-050" in second
