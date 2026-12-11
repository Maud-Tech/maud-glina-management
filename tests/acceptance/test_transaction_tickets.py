"""Boletas vistas pela operação que usa a API interna do Management."""

import pytest

from maud.modules.transactions.models import PolicyProcessingState, TransactionTicket
from maud.modules.transactions.tests.factories import TODAY, create_setup
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


def test_open_day_accepts_one_idempotent_contribution_ticket(api: ApiClient) -> None:
    setup = create_setup()
    PolicyProcessingState.objects.create(
        policy=setup.policy,
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,
    )
    body = {
        "policy_id": str(setup.policy.id),
        "transaction_type": "CONTRIBUTION",
        "operation_date": TODAY.isoformat(),
        "settlement_date": TODAY.isoformat(),
        "policy_share_quantity": "1000",
        "legs": [
            {
                "account_id": str(setup.account.id),
                "asset_id": str(setup.cash_asset.id),
                "quantity": "10000",
            }
        ],
    }

    first = api.post("/transaction-tickets", body, idempotency_key="capital-1")
    repeated = api.post("/transaction-tickets", body, idempotency_key="capital-1")

    assert first.status_code == 201
    assert repeated.json() == first.json()
    assert TransactionTicket.objects.get().policy_share_quantity == 1000
