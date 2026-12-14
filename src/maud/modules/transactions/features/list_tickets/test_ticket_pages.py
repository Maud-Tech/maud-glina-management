from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from django.contrib.auth.models import Permission
from django.test import Client

from maud.modules.transactions.domain.ticket import LegData
from maud.modules.transactions.features.create_ticket.handler import CreateTicketCommand
from maud.modules.transactions.features.create_ticket.handler import execute as create_ticket
from maud.modules.transactions.models import (
    CapitalMovementAccount,
    PolicyProcessingState,
    TransactionTicket,
)
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def list_url(setup: Any) -> str:
    return f"/transactions/?policy={setup.policy.id}"


def new_url(setup: Any) -> str:
    return f"/transactions/new/?policy={setup.policy.id}"


def detail_url(setup: Any, ticket: Any) -> str:
    return f"/transactions/policies/{setup.policy.id}/tickets/{ticket.id}/"


def capital_account_url(setup: Any) -> str:
    return f"/transactions/policies/{setup.policy.id}/capital-movement-account/"


def open_processing(setup: Any) -> PolicyProcessingState:
    return PolicyProcessingState.objects.create(
        policy=setup.policy,
        processing_date=TODAY,
        status="OPEN",
        updated_by=setup.actor,
    )


def contribution(setup: Any) -> Any:
    return create_ticket(
        CreateTicketCommand(
            actor_id=setup.actor.id,
            policy_id=setup.policy.id,
            transaction_type="CONTRIBUTION",
            operation_date=TODAY,
            settlement_date=TODAY,
            legs=(LegData(setup.account.id, setup.cash_asset.id, Decimal("10000")),),
        )
    )


def trade_form(setup: Any, **changes: Any) -> dict[str, str]:
    data = {
        "transaction_type": "BUY",
        "operation_date": TODAY.isoformat(),
        "settlement_date": TODAY.isoformat(),
        "policy_share_quantity": "",
        "observation": "Ordem 5842",
        "source_provider": "OMS",
        "source_locator": "5842",
        "leg_1_account": str(setup.account.id),
        "leg_1_asset": str(setup.asset.id),
        "leg_1_quantity": "100",
        "leg_1_unit_price": "10",
        "leg_1_financial_amount": "1000",
        "leg_2_account": str(setup.account.id),
        "leg_2_asset": str(setup.cash_asset.id),
        "leg_2_quantity": "-1000",
        "leg_2_unit_price": "",
        "leg_2_financial_amount": "1000",
    }
    data.update(changes)
    return data


def test_ticket_page_requires_login_and_view_permission(
    client: Client, django_user_model: Any
) -> None:
    setup = create_setup()

    assert client.get(list_url(setup)).status_code == 302
    client.force_login(django_user_model.objects.create_user("without-ticket-access"))
    assert client.get(list_url(setup)).status_code == 403


def test_ticket_page_lists_policy_tickets_and_open_processing_day(
    admin_client: Client,
) -> None:
    setup = create_setup()
    open_processing(setup)
    contribution(setup)

    page = admin_client.get(list_url(setup)).content.decode()

    assert "POL-TICKET" in page
    assert "Aberto" in page
    assert "Aporte" in page
    assert "10.000" in page


def test_ticket_page_filters_tickets_by_date_type_and_account(admin_client: Client) -> None:
    setup = create_setup()
    open_processing(setup)
    contribution(setup)
    response = admin_client.get(
        list_url(setup) + f"&type=CONTRIBUTION&account={setup.account.id}&from={TODAY}&to={TODAY}"
    )

    assert response.status_code == 200
    assert "Aporte" in response.content.decode()


def test_ticket_page_configures_default_capital_movement_account(
    admin_client: Client,
) -> None:
    setup = create_setup()

    response = admin_client.post(
        capital_account_url(setup),
        {"currency": "EUR", "account_id": str(setup.second_account.id)},
    )

    configured = CapitalMovementAccount.objects.get(policy=setup.policy, currency_id="USD")
    assert response.status_code == 302
    assert configured.account_id == setup.second_account.id


def test_ticket_page_shows_only_active_accounts_of_policy_currency_for_default(
    admin_client: Client,
) -> None:
    setup = create_setup()
    setup.second_account.status = "INACTIVE"
    setup.second_account.save(update_fields=["status", "updated_at"])

    response = admin_client.get(f"/products/{setup.policy.product_id}/accounts/")

    panel = response.context["account_panels"][0]
    assert [item.id for item in panel["accounts"]] == [setup.account.id]
    assert "Conta padrão em USD" in response.content.decode()
    assert "Conta padrão em USD" not in admin_client.get(list_url(setup)).content.decode()


def test_ticket_create_page_requires_add_permission(client: Client, django_user_model: Any) -> None:
    setup = create_setup()
    user = django_user_model.objects.create_user("ticket-viewer")
    user.user_permissions.add(Permission.objects.get(codename="view_transactionticket"))
    client.force_login(user)

    assert client.get(new_url(setup)).status_code == 403


def test_ticket_page_creates_trade_with_asset_and_cash_legs(admin_client: Client) -> None:
    setup = create_setup()
    open_processing(setup)

    response = admin_client.post(new_url(setup), trade_form(setup))

    ticket = TransactionTicket.objects.get()
    assert response.status_code == 302
    assert {leg.quantity for leg in ticket.legs.all()} == {
        Decimal("100"),
        Decimal("-1000"),
    }


def test_ticket_page_creates_capital_movement_for_share_processing(
    admin_client: Client,
) -> None:
    setup = create_setup()
    open_processing(setup)
    data = trade_form(
        setup,
        transaction_type="CONTRIBUTION",
        leg_1_asset=str(setup.cash_asset.id),
        leg_1_quantity="10000",
        leg_1_unit_price="",
        leg_1_financial_amount="10000",
        leg_2_account="",
        leg_2_asset="",
        leg_2_quantity="",
        leg_2_financial_amount="",
    )

    response = admin_client.post(new_url(setup), data)

    ticket = TransactionTicket.objects.get()
    assert response.status_code == 302
    assert ticket.policy_share_quantity is None
    assert ticket.legs.get().quantity == Decimal("10000")


def test_ticket_edit_page_requires_change_permission(
    client: Client, django_user_model: Any
) -> None:
    setup = create_setup()
    open_processing(setup)
    ticket = contribution(setup)
    user = django_user_model.objects.create_user("ticket-read-only")
    user.user_permissions.add(Permission.objects.get(codename="view_transactionticket"))
    client.force_login(user)

    page = client.get(detail_url(setup, ticket)).content.decode()

    assert "disabled" in page
    assert client.post(detail_url(setup, ticket), trade_form(setup)).status_code == 403


def test_ticket_page_updates_ticket_while_processing_is_open(admin_client: Client) -> None:
    setup = create_setup()
    open_processing(setup)
    ticket = contribution(setup)
    data = trade_form(
        setup,
        transaction_type="CONTRIBUTION",
        leg_1_asset=str(setup.cash_asset.id),
        leg_1_quantity="12000",
        leg_2_account="",
        leg_2_asset="",
        leg_2_quantity="",
        leg_2_financial_amount="",
    )

    response = admin_client.post(detail_url(setup, ticket), data)

    ticket = TransactionTicket.objects.get(pk=ticket.id)
    assert response.status_code == 302
    assert ticket.policy_share_quantity is None
    assert ticket.legs.get().quantity == Decimal("12000")


def test_ticket_page_shows_ticket_validation_error_in_the_related_field(
    admin_client: Client,
) -> None:
    setup = create_setup()
    open_processing(setup)

    response = admin_client.post(
        new_url(setup),
        trade_form(setup, settlement_date=(TODAY - timedelta(days=1)).isoformat()),
    )

    assert response.status_code == 422
    assert "A liquidação não pode ser anterior à operação" in response.content.decode()
    assert not TransactionTicket.objects.exists()


def test_ticket_page_does_not_offer_editing_after_day_is_closed(admin_client: Client) -> None:
    setup = create_setup()
    state = open_processing(setup)
    ticket = contribution(setup)
    state.status = "CLOSED"
    state.save(update_fields=["status"])

    page = admin_client.get(detail_url(setup, ticket)).content.decode()

    assert "somente para consulta" in page
    assert "Salvar boleta" not in page
    assert "disabled" in page


def test_ticket_page_closes_processing_day_and_disables_writes(admin_client: Client) -> None:
    setup = create_setup()
    open_processing(setup)

    response = admin_client.post(
        f"/transactions/policies/{setup.policy.id}/processing-state/", {"action": "close"}
    )

    assert response.status_code == 302
    assert PolicyProcessingState.objects.get().status == "CLOSED"
    assert "Nova boleta" not in admin_client.get(list_url(setup)).content.decode()


def test_ticket_from_another_policy_is_not_found(admin_client: Client) -> None:
    setup = create_setup()
    open_processing(setup)
    ticket = contribution(setup)

    response = admin_client.get(f"/transactions/policies/{uuid4()}/tickets/{ticket.id}/")

    assert response.status_code == 404


def test_transaction_navigation_requires_view_permission(
    client: Client, django_user_model: Any
) -> None:
    create_setup()
    user = django_user_model.objects.create_user("navigation-user")
    client.force_login(user)
    without_permission = client.get("/").content.decode()
    user.user_permissions.add(Permission.objects.get(codename="view_transactionticket"))
    user = django_user_model.objects.get(pk=user.pk)
    client.force_login(user)
    with_permission = client.get("/").content.decode()

    assert ">Boletas<" not in without_permission
    assert ">Boletas<" in with_permission
