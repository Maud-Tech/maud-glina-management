from typing import Any

import pytest
from django.test import Client

from maud.modules.accounts.conftest import provider
from maud.modules.accounts.models import FeeSchedule, ServiceLink
from maud.modules.accounts.responses import AccountResponse

pytestmark = pytest.mark.django_db
FEE_FORM = {
    "variable_rate_pct": "0,25",
    "fixed_period": "MONTHLY",
    "rate_convention": "LINEAR",
    "day_count_basis": "252",
    "calculation_base": "NET_ASSETS",
    "accrual_frequency": "MONTHLY",
    "billing_frequency": "MONTHLY",
    "effective_from": "2026-12-01",
}


def base(policy: Any) -> str:
    return f"/products/{policy.product_id}/accounts/"


def test_policy_tab_links_a_manager_and_takes_its_fee(admin_client: Client, policy: Any) -> None:
    manager = provider("Gestora Alfa", "MANAGER")
    page = admin_client.get(base(policy)).content.decode()

    linked = admin_client.post(base(policy) + "links/", {"choice": f"{manager.id}:MANAGER"})
    fee_url = base(policy) + f"fees/new/?provider={manager.id}"
    missing_day = admin_client.post(fee_url, FEE_FORM)
    saved = admin_client.post(fee_url, {**FEE_FORM, "accrual_day_of_month": "10"})
    after = admin_client.get(base(policy)).content.decode()

    assert (
        '<optgroup label="Gestora"><option value="' + f'{manager.id}:MANAGER">Gestora Alfa' in page
    )
    assert linked["Location"] == fee_url
    assert missing_day.status_code == 422
    assert saved["Location"] == base(policy)
    fee = FeeSchedule.objects.get(provider_id=manager.id)
    assert (fee.policy_id, fee.accrual_day_of_month) == (policy.id, 10)
    assert "provisão mensal (dia 10)" in after


def test_fee_page_of_an_unlinked_provider_is_404(admin_client: Client, policy: Any) -> None:
    manager = provider("Gestora Alfa", "MANAGER")

    assert admin_client.get(base(policy) + f"fees/new/?provider={manager.id}").status_code == 404


def test_account_link_and_unlink_by_the_page(
    admin_client: Client, policy: Any, account: AccountResponse
) -> None:
    admin = provider("Administradora Beta", "ADMINISTRATOR")
    detail = base(policy) + f"{account.id}/"

    linked = admin_client.post(detail + "links/", {"choice": f"{admin.id}:ADMINISTRATOR"})
    link = ServiceLink.objects.get()
    page = admin_client.get(detail).content.decode()
    missing = admin_client.post(base(policy) + f"links/{link.id}/end/", {"reason": "trocou"})
    response = admin_client.post(
        base(policy) + f"links/{link.id}/end/", {"reason": "trocou", "exit_date": "2026-12-01"}
    )

    assert linked["Location"] == detail + f"fees/new/?provider={admin.id}"
    assert "Administradora Beta" in page and "Desvincular" in page
    assert 'name="exit_date"' in page
    assert missing["Location"] == detail  # sem data de saída, volta sem desvincular
    assert response["Location"] == detail
    assert str(ServiceLink.objects.get().exit_date) == "2026-12-01"


def test_linking_needs_permission(client: Client, django_user_model: Any, policy: Any) -> None:
    client.force_login(django_user_model.objects.create_user("sem-acesso", password="x"))
    manager = provider("Gestora Alfa", "MANAGER")

    response = client.post(base(policy) + "links/", {"choice": f"{manager.id}:MANAGER"})

    assert response.status_code == 403
