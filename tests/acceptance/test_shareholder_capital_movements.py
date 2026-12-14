from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from django.db import IntegrityError

from maud.modules.transactions.models import (
    CapitalMovementAccount,
    CapitalMovementInbox,
    PolicyProcessingState,
    TransactionTicket,
)
from maud.modules.transactions.tests.factories import TODAY, TransactionSetup, create_setup
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


def body(setup: TransactionSetup, operation_type: str = "CONTRIBUTION") -> dict[str, object]:
    return {
        "operation_id": str(uuid4()),
        "product_code": setup.policy.product.code,
        "operation_type": operation_type,
        "paid_amount": "1000.00",
        "currency": "USD",
        "paid_at": datetime.combine(TODAY, datetime.min.time(), tzinfo=UTC).isoformat(),
        "payment_reference": "payment-1",
    }


def configure(setup: TransactionSetup) -> None:
    CapitalMovementAccount.objects.create(
        policy=setup.policy, currency_id="USD", account=setup.account
    )


def test_settled_contribution_creates_positive_cash_ticket(api: ApiClient) -> None:
    setup = create_setup()
    configure(setup)

    response = api.post("/capital-movements/settled", body(setup), idempotency_key="capital-1")

    assert response.status_code == 201
    ticket = TransactionTicket.objects.get()
    assert ticket.transaction_type == "CONTRIBUTION"
    assert ticket.legs.get().quantity == Decimal("1000.00")


def test_settled_redemption_creates_negative_cash_ticket(api: ApiClient) -> None:
    setup = create_setup()
    configure(setup)

    response = api.post(
        "/capital-movements/settled",
        body(setup, "REDEMPTION"),
        idempotency_key="capital-2",
    )

    assert response.status_code == 201
    assert TransactionTicket.objects.get().legs.get().quantity == Decimal("-1000.00")


def test_repeated_operation_creates_only_one_ticket(api: ApiClient) -> None:
    setup = create_setup()
    configure(setup)
    request = body(setup)

    first = api.post("/capital-movements/settled", request, idempotency_key="capital-3")
    second = api.post("/capital-movements/settled", request, idempotency_key="capital-4")

    assert first.json()["ticket_id"] == second.json()["ticket_id"]
    assert TransactionTicket.objects.count() == 1


def test_first_movement_opens_processing_on_settlement_date(api: ApiClient) -> None:
    setup = create_setup()
    configure(setup)

    api.post("/capital-movements/settled", body(setup), idempotency_key="capital-5")

    state = PolicyProcessingState.objects.get()
    assert (state.processing_date, state.status) == (TODAY, "OPEN")


def test_closed_previous_day_opens_next_day_and_books_future_movement(api: ApiClient) -> None:
    setup = create_setup()
    configure(setup)
    PolicyProcessingState.objects.create(
        policy=setup.policy,
        processing_date=TODAY - timedelta(days=1),
        status="CLOSED",
        updated_by=setup.actor,
    )

    response = api.post("/capital-movements/settled", body(setup), idempotency_key="capital-6")

    assert response.json()["status"] == "BOOKED"
    state = PolicyProcessingState.objects.get()
    assert (state.processing_date, state.status) == (TODAY, "OPEN")


def test_late_movement_is_persisted_as_pending(api: ApiClient) -> None:
    setup = create_setup()
    configure(setup)
    PolicyProcessingState.objects.create(
        policy=setup.policy,
        processing_date=TODAY,
        status="CLOSED",
        updated_by=setup.actor,
    )

    response = api.post("/capital-movements/settled", body(setup), idempotency_key="capital-7")

    assert response.json()["status"] == "PENDING"
    assert "reprocessamento" in CapitalMovementInbox.objects.get().pending_reason
    assert not TransactionTicket.objects.exists()


def test_missing_default_account_is_persisted_as_pending(api: ApiClient) -> None:
    setup = create_setup()

    response = api.post("/capital-movements/settled", body(setup), idempotency_key="capital-8")

    assert response.json()["status"] == "PENDING"
    assert CapitalMovementInbox.objects.get().pending_reason
    assert not TransactionTicket.objects.exists()


def test_unknown_product_code_is_rejected_without_booking(api: ApiClient) -> None:
    setup = create_setup()
    request = body(setup)
    request["product_code"] = "999999999999"

    response = api.post("/capital-movements/settled", request, idempotency_key="capital-9")

    assert (response.status_code, response.json()["code"]) == (404, "capital_policy_not_found")
    assert not CapitalMovementInbox.objects.exists()


def test_only_one_default_capital_account_exists_per_policy_and_currency() -> None:
    setup = create_setup()
    CapitalMovementAccount.objects.create(
        policy=setup.policy, currency_id="USD", account=setup.account
    )

    with pytest.raises(IntegrityError):
        CapitalMovementAccount.objects.create(
            policy=setup.policy, currency_id="USD", account=setup.second_account
        )
