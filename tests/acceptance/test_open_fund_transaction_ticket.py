"""Boleta de fundo aberto aceita o financeiro antes de conhecer as unidades."""

from datetime import timedelta

import pytest

from maud.modules.transactions.models import PolicyProcessingState, TransactionTicket
from maud.modules.transactions.tests.factories import TODAY, create_setup
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


def test_open_fund_application_waits_for_exact_quotation_quantity(api: ApiClient) -> None:
    setup = create_setup()
    PolicyProcessingState.objects.create(
        policy=setup.policy,
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,
    )

    response = api.post(
        "/transaction-tickets",
        {
            "policy_id": str(setup.policy.id),
            "transaction_type": "BUY",
            "operation_date": TODAY.isoformat(),
            "settlement_date": (TODAY + timedelta(days=1)).isoformat(),
            "quotation_date": (TODAY + timedelta(days=2)).isoformat(),
            "legs": [
                {
                    "account_id": str(setup.account.id),
                    "asset_id": str(setup.open_fund_asset.id),
                    "financial_amount": "1200",
                },
                {
                    "account_id": str(setup.account.id),
                    "asset_id": str(setup.cash_asset.id),
                    "quantity": "-1200",
                },
            ],
        },
        idempotency_key="open-fund-acceptance-1",
    )

    ticket = TransactionTicket.objects.get()
    assert response.status_code == 201
    assert ticket.quotation_date == TODAY + timedelta(days=2)
    assert ticket.legs.get(asset_id=setup.open_fund_asset.id).quantity is None
