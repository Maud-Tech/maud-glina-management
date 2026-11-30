import pytest

from maud.modules.providers.domain.provider import (
    ProviderRole,
    check_role,
    normalize_bic,
    validate_roles,
)
from maud.shared.errors import DomainError


def test_roles_are_normalized_deduplicated_and_sorted() -> None:
    assert validate_roles([" broker", "CUSTODIAN", "broker"]) == ("BROKER", "CUSTODIAN")


@pytest.mark.parametrize(
    ("roles", "code"),
    [
        ([], "provider_roles_required"),
        (["  "], "provider_roles_required"),
        (["BANK"], "provider_role_unknown"),
    ],
)
def test_invalid_roles_are_rejected(roles: list[str], code: str) -> None:
    with pytest.raises(DomainError) as error:
        validate_roles(roles)
    assert error.value.code == code


@pytest.mark.parametrize(
    ("raw", "clean"), [("chasus33", "CHASUS33"), ("DEUT DEFF 500", "DEUTDEFF500"), ("", "")]
)
def test_bic_is_normalized(raw: str, clean: str) -> None:
    assert normalize_bic(raw) == clean


@pytest.mark.parametrize("raw", ["CHAS", "CHASUS3", "12345678", "CHASUS33XX"])
def test_invalid_bic_is_rejected(raw: str) -> None:
    with pytest.raises(DomainError) as error:
        normalize_bic(raw)
    assert error.value.code == "provider_bic_invalid"


def test_missing_role_names_the_provider() -> None:
    with pytest.raises(DomainError) as error:
        check_role(("BROKER",), ProviderRole.CUSTODIAN, "Banco X")
    assert error.value.code == "provider_role_missing"
    assert "Banco X não está cadastrado como custodiante" in error.value.message
