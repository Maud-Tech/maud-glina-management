import pytest

from maud.modules.accounts.models import PolicyAccount
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db


def test_account_is_opened_without_its_own_validity(
    api: ApiClient, policy: object, custodian: object
) -> None:
    response = api.post(
        f"/policies/{policy.id}/accounts",  # type: ignore[attr-defined]
        {
            "custodian_id": str(custodian.id),  # type: ignore[attr-defined]
            "external_id": "CUST-NO-DATES",
        },
    )

    assert response.status_code == 201
    account = PolicyAccount.objects.get(pk=response.json()["id"])
    assert not hasattr(account, "effective_from")
    assert not hasattr(account, "effective_until")
    assert not hasattr(account, "cash_account_id")
