import pytest
from django.test import Client

pytestmark = pytest.mark.django_db


def test_insurer_with_custodian_role_appears_as_custodian(
    admin_client: Client, bank: object
) -> None:
    response = admin_client.post(
        "/providers/new/",
        {
            "entity_id": str(bank.id),  # type: ignore[attr-defined]
            "roles": ["INSURER", "CUSTODIAN"],
            "swift_bic": "",
            "notes": "",
        },
    )

    page = admin_client.get("/providers/", {"role": "CUSTODIAN"}).content.decode()
    assert response.status_code == 302
    assert "Banco Custódia" in page
