from datetime import date
from decimal import Decimal

import pytest
from django.apps import apps

from maud.modules.positions.features.schedule_cost_payment.handler import (
    ScheduleCostPaymentCommand,
    execute,
)
from maud.modules.positions.models import CostPayable
from maud.modules.transactions.tests.factories import TransactionSetup, create_setup
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db
PAYMENT_DATE = date(2027, 1, 4)


def payable_setup() -> tuple[TransactionSetup, CostPayable]:
    setup = create_setup()
    apps.get_model("transactions", "PolicyProcessingState").objects.create(
        policy=setup.policy,
        processing_date=PAYMENT_DATE,
        status="OPEN",
        updated_by=setup.actor,
    )
    payable = CostPayable.objects.create(
        policy=setup.policy,
        provider_id=setup.account.custodian_id,
        account=setup.account,
        payment_account=setup.account,
        currency="USD",
        competence_start=date(2026, 12, 1),
        competence_end=date(2026, 12, 31),
        amount=Decimal("25.50"),
    )
    return setup, payable


def test_schedules_one_internal_cash_ticket() -> None:
    setup, payable = payable_setup()

    ticket_id = execute(ScheduleCostPaymentCommand(setup.actor.id, payable.id, PAYMENT_DATE))

    payable.refresh_from_db()
    ticket = apps.get_model("transactions", "TransactionTicket").objects.get(pk=ticket_id)
    leg = ticket.legs.get()
    assert ticket.transaction_type == "COST_PAYMENT"
    assert ticket.operation_date == PAYMENT_DATE
    assert ticket.settlement_date == PAYMENT_DATE
    assert leg.account_id == setup.account.id
    assert leg.asset_id == setup.cash_asset.id
    assert leg.quantity == Decimal("-25.50")
    assert payable.payment_ticket_id == ticket.id
    assert payable.payment_scheduled_for == PAYMENT_DATE


def test_does_not_schedule_the_same_payable_twice() -> None:
    setup, payable = payable_setup()
    command = ScheduleCostPaymentCommand(setup.actor.id, payable.id, PAYMENT_DATE)
    execute(command)

    with pytest.raises(DomainError) as error:
        execute(command)

    assert error.value.code == "cost_payment_already_scheduled"
    assert (
        apps.get_model("transactions", "TransactionTicket")
        .objects.filter(transaction_type="COST_PAYMENT")
        .count()
        == 1
    )


def test_rejects_a_closed_payment_date() -> None:
    setup, payable = payable_setup()

    with pytest.raises(DomainError) as error:
        execute(ScheduleCostPaymentCommand(setup.actor.id, payable.id, date(2027, 1, 1)))

    assert error.value.code == "cost_payment_date_closed"
