from datetime import UTC, datetime
from uuid import uuid4

import pytest

from maud.modules.transactions.models import CapitalMovementAccount, TransactionTicket
from maud.modules.transactions.tests.factories import TODAY, create_setup
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


def test_pending_movement_is_rechecked_and_booked_with_same_idempotency_key(
    api: ApiClient,
) -> None:
    setup = create_setup()
    request = {
        "operation_id": str(uuid4()),
        "product_code": setup.policy.product.code,
        "operation_type": "CONTRIBUTION",
        "paid_amount": "1000.00",
        "currency": "USD",
        "paid_at": datetime.combine(TODAY, datetime.min.time(), tzinfo=UTC).isoformat(),
        "payment_reference": "payment-retry",
    }

    pending = api.post("/capital-movements/settled", request, idempotency_key="same-delivery-key")
    CapitalMovementAccount.objects.create(
        policy=setup.policy, currency_id="USD", account=setup.account
    )
    booked = api.post("/capital-movements/settled", request, idempotency_key="same-delivery-key")

    assert (pending.status_code, pending.json()["status"]) == (202, "PENDING")
    assert (booked.status_code, booked.json()["status"]) == (201, "BOOKED")
    assert TransactionTicket.objects.count() == 1
