"""Toda rota que grava pede o escopo de escrita (ADR 0013).

Chave de leitura em rota que não é GET: sempre 403, antes de olhar o corpo. Rota nova que grava e
esqueceu `auth=WRITE_KEY` faz este teste falhar.
"""

import re

import pytest
from django.test import Client, override_settings

from maud.config.api import api
from maud.shared.testing import TEST_API_KEY

ZERO_UUID = "00000000-0000-0000-0000-000000000000"
READ_ONLY_METHODS = {"get", "head", "options"}


@pytest.mark.django_db
def test_every_write_operation_refuses_a_read_only_key_with_403() -> None:
    client = Client()
    accepted = []
    with override_settings(MAUD_API_KEYS=[TEST_API_KEY]):
        for path, operations in api.get_openapi_schema()["paths"].items():
            url = re.sub(r"\{[^}]+\}", ZERO_UUID, path)
            for method in operations:
                if method in READ_ONLY_METHODS:
                    continue
                response = getattr(client, method)(
                    url, {}, content_type="application/json", headers={"X-Api-Key": TEST_API_KEY}
                )
                if response.status_code != 403:
                    accepted.append(f"{method.upper()} {path} -> {response.status_code}")
    assert not accepted, f"Rotas de escrita aceitando chave de leitura: {accepted}"
