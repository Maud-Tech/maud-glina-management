from typing import Any

import pytest
from django.test import Client

from maud.modules.accounts.conftest import provider
from maud.modules.accounts.models import FeeSchedule, PolicyProvider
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


def test_providers_tab_adds_a_manager_and_takes_its_fee(admin_client: Client, policy: Any) -> None:
    manager = provider("Gestora Alfa", "ASSET_MANAGER")
    tab = f"/products/{policy.product_id}/providers/"
    page = admin_client.get(tab).content.decode()

    linked = admin_client.post(
        base(policy) + "links/?from=providers", {"choice": f"{manager.id}:ASSET_MANAGER"}
    )
    fee_url = base(policy) + f"fees/new/?provider={manager.id}&from=providers"
    missing_day = admin_client.post(fee_url, FEE_FORM)
    saved = admin_client.post(fee_url, {**FEE_FORM, "accrual_day_of_month": "10"})
    after = admin_client.get(tab).content.decode()

    assert f'<option value="{manager.id}:ASSET_MANAGER">Gestora Alfa' in page
    assert linked["Location"] == fee_url
    assert missing_day.status_code == 422
    assert saved["Location"] == tab
    fee = FeeSchedule.objects.get(provider_id=manager.id)
    assert (fee.policy_id, fee.accrual_day_of_month) == (policy.id, 10)
    assert "provisão mensal (dia 10)" in after


def test_fee_page_of_an_unlinked_provider_is_404(admin_client: Client, policy: Any) -> None:
    manager = provider("Gestora Alfa", "ASSET_MANAGER")

    assert admin_client.get(base(policy) + f"fees/new/?provider={manager.id}").status_code == 404


def test_account_page_does_not_link_providers(
    admin_client: Client, policy: Any, account: AccountResponse
) -> None:
    admin = provider("Administradora Beta", "ADMINISTRATOR")
    detail = base(policy) + f"{account.id}/"

    refused = admin_client.post(detail + "links/", {"choice": f"{admin.id}:ADMINISTRATOR"})
    page = admin_client.get(detail).content.decode()

    assert refused.status_code == 404  # a conta não recebe vínculo: a rota não existe
    assert not PolicyProvider.objects.exists()
    assert "Vincular prestador" not in page


def test_policy_link_is_removed_from_the_providers_tab(admin_client: Client, policy: Any) -> None:
    admin = provider("Administradora Beta", "ADMINISTRATOR")
    tab = f"/products/{policy.product_id}/providers/"
    admin_client.post(base(policy) + "links/", {"choice": f"{admin.id}:ADMINISTRATOR"})
    link = PolicyProvider.objects.get()
    page = admin_client.get(tab).content.decode()
    end = base(policy) + f"links/{link.id}/end/?from=providers"

    missing = admin_client.post(end, {"reason": "trocou"})
    response = admin_client.post(end, {"reason": "trocou", "exit_date": "2026-12-01"})

    assert "Administradora Beta" in page and 'name="exit_date"' in page
    assert missing["Location"] == tab  # sem data de saída, volta sem remover
    assert response["Location"] == tab
    assert str(PolicyProvider.objects.get().exit_date) == "2026-12-01"


def test_linking_needs_permission(client: Client, django_user_model: Any, policy: Any) -> None:
    client.force_login(django_user_model.objects.create_user("sem-acesso", password="x"))
    manager = provider("Gestora Alfa", "ASSET_MANAGER")

    response = client.post(base(policy) + "links/", {"choice": f"{manager.id}:ASSET_MANAGER"})

    assert response.status_code == 403
