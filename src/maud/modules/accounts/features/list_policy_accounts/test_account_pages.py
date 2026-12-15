from typing import Any
from uuid import uuid4

import pytest
from django.apps import apps
from django.contrib.auth.models import Permission
from django.test import Client

from maud.modules.accounts.models import CostPaymentAccount, FeeSchedule, PolicyAccount
from maud.modules.accounts.responses import AccountResponse, FeeScheduleResponse

pytestmark = pytest.mark.django_db


def base(policy: Any) -> str:
    return f"/products/{policy.product_id}/accounts/"


def form(custodian: Any, **changes: Any) -> dict[str, Any]:
    data = {
        "account_type": "CUSTODY",
        "external_id": "CUST-777",
        "custodian_id": str(custodian.id),
        "currency": "USD",
        "executed_by": "CUSTODIAN",
        "broker_id": "",
        "order_channel": "SWIFT",
        "effective_from": "2026-12-01",
        "statement_source": "SWIFT_MT535",
        "statement_frequency": "DAILY",
        "asset_identifier": "ISIN",
    }
    data.update(changes)
    return data


def test_accounts_tab_requires_login_and_permission(
    client: Client, django_user_model: Any, policy: Any
) -> None:
    assert client.get(base(policy)).status_code == 302
    client.force_login(django_user_model.objects.create_user("sem-acesso", password="x"))
    assert client.get(base(policy)).status_code == 403


def test_product_detail_links_the_accounts_tab_only_with_permission(
    admin_client: Client, client: Client, django_user_model: Any, policy: Any
) -> None:
    user = django_user_model.objects.create_user("produto", password="x")
    user.user_permissions.add(Permission.objects.get(codename="view_product"))
    client.force_login(user)

    assert base(policy) in admin_client.get(f"/products/{policy.product_id}/").content.decode()
    assert base(policy) not in client.get(f"/products/{policy.product_id}/").content.decode()


def test_accounts_tab_lists_accounts_with_fee_in_force(
    admin_client: Client, policy: Any, account: AccountResponse, custodian_fee: FeeScheduleResponse
) -> None:
    page = admin_client.get(base(policy)).content.decode()

    assert "CUST-001" in page
    assert "Banco Custódia" in page
    assert "v1 · mínimo USD 500,00 ou 0,08% a.a." in page


def test_account_is_opened_by_the_page_as_draft(
    admin_client: Client, policy: Any, custodian: Any
) -> None:
    response = admin_client.post(base(policy) + "new/", form(custodian))

    account = PolicyAccount.objects.get()
    assert response["Location"] == base(policy) + f"{account.id}/"
    assert (account.status, account.currency_id) == ("DRAFT", "USD")


def test_broker_required_shows_in_the_broker_field(
    admin_client: Client, policy: Any, custodian: Any
) -> None:
    response = admin_client.post(base(policy) + "new/", form(custodian, executed_by="BROKER"))

    assert response.status_code == 422
    assert "informe a corretora principal" in response.content.decode()
    assert not PolicyAccount.objects.exists()


def test_activation_without_fee_explains_what_is_missing(
    admin_client: Client, policy: Any, account: AccountResponse
) -> None:
    page = admin_client.get(base(policy) + f"{account.id}/").content.decode()

    assert "Ainda não dá para ativar" in page
    assert "o custo do custodiante em vigor" in page


def test_activation_by_the_page_after_the_fee(
    admin_client: Client, policy: Any, account: AccountResponse, custodian_fee: FeeScheduleResponse
) -> None:
    response = admin_client.post(
        base(policy) + f"{account.id}/status/", {"status": "ACTIVE", "reason": "ok"}
    )
    edit = admin_client.get(base(policy) + f"{account.id}/edit/").content.decode()

    assert response["Location"] == base(policy) + f"{account.id}/"
    assert PolicyAccount.objects.get().status == "ACTIVE"
    assert "disabled" in edit.split('name="external_id"')[1].split(">")[0]


def test_fee_page_marks_previous_values_and_requires_reason_from_v2(
    admin_client: Client, policy: Any, account: AccountResponse, custodian_fee: FeeScheduleResponse
) -> None:
    url = base(policy) + f"{account.id}/fees/new/"
    page = admin_client.get(url).content.decode()
    data = {
        "minimum_amount": "400,00",
        "variable_rate_pct": "0,07",
        "fixed_period": "MONTHLY",
        "rate_convention": "LINEAR",
        "day_count_basis": "252",
        "calculation_base": "MARKET_VALUE",
        "accrual_frequency": "DAILY",
        "billing_frequency": "MONTHLY",
        "prorate_partial_periods": "on",
        "effective_from": "2027-01-01",
    }

    refused = admin_client.post(url, data)
    saved = admin_client.post(url, {**data, "reason": "renegociado"})

    assert "Na v1: <s>USD 500,00</s>" in page
    assert "USD 31,75 por dia" in page
    assert refused.status_code == 422
    assert "Diga o motivo" in refused.content.decode()
    assert saved["Location"] == base(policy) + f"{account.id}/"
    assert FeeSchedule.objects.get(version=2).minimum_amount == 400


def test_insurer_fee_page_makes_the_insurer_a_provider(admin_client: Client, policy: Any) -> None:
    response = admin_client.post(
        base(policy) + "fees/new/",
        {
            "variable_rate_pct": "0,5",
            "fixed_period": "MONTHLY",
            "rate_convention": "LINEAR",
            "day_count_basis": "252",
            "calculation_base": "NET_ASSETS",
            "accrual_frequency": "DAILY",
            "billing_frequency": "MONTHLY",
            "effective_from": "2026-12-01",
        },
    )

    fee = FeeSchedule.objects.get()
    insurer = apps.get_model("providers", "ServiceProvider").objects.get(pk=fee.provider_id)
    assert response["Location"] == base(policy)
    assert (fee.policy_id, insurer.roles) == (policy.id, ["INSURER"])


def test_account_of_another_product_is_404(
    admin_client: Client, policy: Any, account: AccountResponse
) -> None:
    assert admin_client.get(f"/products/{uuid4()}/accounts/{account.id}/").status_code == 404


def test_accounts_tab_configures_cost_payment_account(
    admin_client: Client, policy: Any, account: AccountResponse
) -> None:
    PolicyAccount.objects.filter(id=account.id).update(status="ACTIVE")
    response = admin_client.post(
        f"/accounts/policies/{policy.id}/cost-payment-account/",
        {"account_id": str(account.id)},
    )
    page = admin_client.get(base(policy)).content.decode()

    assert response["Location"] == base(policy)
    assert CostPaymentAccount.objects.get().account_id == account.id
    assert "Conta pagadora de custos" in page
