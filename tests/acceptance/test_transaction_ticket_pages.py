"""Aceitação da operação de boletas pela interface de gestão."""

from decimal import Decimal

import pytest
from django.test import Client

from maud.modules.transactions.models import PolicyProcessingState, TransactionTicket
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def test_operator_records_contribution_and_sees_it_in_policy_tickets(
    admin_client: Client,
) -> None:
    setup = create_setup()
    PolicyProcessingState.objects.create(
        policy=setup.policy,
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,
    )

    response = admin_client.post(
        f"/transactions/new/?policy={setup.policy.id}",
        {
            "transaction_type": "CONTRIBUTION",
            "operation_date": TODAY.isoformat(),
            "settlement_date": TODAY.isoformat(),
            "policy_share_quantity": "1000",
            "leg_1_account": str(setup.account.id),
            "leg_1_asset": str(setup.cash_asset.id),
            "leg_1_quantity": "10000",
            "leg_1_unit_price": "",
            "leg_1_financial_amount": "10000",
            "leg_2_account": "",
            "leg_2_asset": "",
            "leg_2_quantity": "",
            "leg_2_unit_price": "",
            "leg_2_financial_amount": "",
            "observation": "Aporte inicial",
            "source_provider": "",
            "source_locator": "",
        },
    )

    ticket = TransactionTicket.objects.get()
    page = admin_client.get(f"/transactions/?policy={setup.policy.id}").content.decode()
    assert response.status_code == 302
    assert ticket.policy_share_quantity == Decimal("1000")
    assert "Aporte" in page
    assert "10.000" in page
