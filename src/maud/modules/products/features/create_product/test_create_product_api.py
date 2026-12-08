"""POST /api/v1/products: o padrão de toda escrita pela API (ADR 0013)."""

from typing import Any

import pytest

from maud.modules.products.models import Product, ProductChange
from maud.shared.testing import ApiClient

pytestmark = pytest.mark.django_db

BODY: dict[str, Any] = {"code": "GLINA-USD-02", "name": "Glina USD Moderado"}


def test_product_is_created_in_draft_with_location_and_api_as_author(
    api: ApiClient, usd: Any
) -> None:
    response = api.post("/products", BODY)

    assert response.status_code == 201
    data = response.json()
    assert (data["code"], data["status"], data["base_currency"]) == ("GLINA-USD-02", "DRAFT", "USD")
    assert response.headers["Location"] == f"/api/v1/products/{data['id']}"
    change = ProductChange.objects.get(action="CREATED")
    assert change.changed_by.username == "api-test-writer"


def test_repeated_request_with_same_key_creates_only_once(api: ApiClient, usd: Any) -> None:
    first = api.post("/products", BODY, idempotency_key="carga-1")
    repeated = api.post("/products", BODY, idempotency_key="carga-1")

    assert repeated.status_code == 201
    assert repeated.json() == first.json()
    assert Product.objects.count() == 1


def test_same_key_with_another_body_is_rejected_with_409(api: ApiClient, usd: Any) -> None:
    api.post("/products", BODY, idempotency_key="carga-1")

    response = api.post("/products", {**BODY, "name": "Outro"}, idempotency_key="carga-1")

    assert response.status_code == 409
    assert response.json()["code"] == "idempotency_key_reused"


def test_dry_run_applies_the_rules_and_writes_nothing(api: ApiClient, usd: Any) -> None:
    ok = api.post("/products?dry_run=true", BODY, idempotency_key="ensaio-1")
    refused = api.post("/products?dry_run=true", {**BODY, "base_currency": "XXX"})

    assert ok.status_code == 200
    assert ok.json()["code"] == "GLINA-USD-02"
    assert "Location" not in ok.headers
    assert (refused.status_code, refused.json()["code"]) == (422, "currency_not_found")
    assert not Product.objects.exists()
    assert api.post("/products", BODY, idempotency_key="ensaio-1").status_code == 201


def test_business_refusal_has_the_same_code_as_the_screen(api: ApiClient, usd: Any) -> None:
    api.post("/products", BODY, idempotency_key="carga-1")

    response = api.post("/products", BODY, idempotency_key="carga-2")

    assert response.status_code == 409
    assert response.json()["code"] == "product_code_taken"


def test_body_out_of_format_is_rejected_with_400_listing_the_fields(api: ApiClient) -> None:
    response = api.post("/products", {"code": "X", "launch_date": "ontem"})

    assert response.status_code == 400
    data = response.json()
    assert data["code"] == "invalid_request"
    assert {field["field"] for field in data["fields"]} >= {"name", "launch_date"}


def test_write_without_idempotency_key_is_rejected_with_400(api: ApiClient, usd: Any) -> None:
    response = api._client.post(
        "/api/v1/products",
        BODY,
        content_type="application/json",
        headers={"X-Api-Key": api.write_key},
    )

    assert response.status_code == 400
    assert not Product.objects.exists()


def test_launch_date_defaults_to_the_sending_date(api: ApiClient, usd: Any) -> None:
    from maud.modules.products.testing import TODAY

    simple = {"code": "EXT-001", "name": "Produto externo", "base_currency": "USD"}
    sent = api.post("/products", simple, idempotency_key="simples").json()
    dated = api.post(
        "/products",
        {**simple, "code": "EXT-002", "launch_date": "2027-01-04", "closing_date": "2030-01-04"},
        idempotency_key="com-datas",
    ).json()

    assert (sent["status"], sent["launch_date"], sent["closing_date"]) == (
        "DRAFT",
        TODAY.isoformat(),
        None,
    )
    assert (dated["launch_date"], dated["closing_date"]) == ("2027-01-04", "2030-01-04")
