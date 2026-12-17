"""Cadastro básico do ambiente: cria o que falta, nunca altera, e roda de novo sem duplicar."""

import copy
import json
from datetime import date
from decimal import Decimal
from io import StringIO
from typing import Any

import pytest
from django.apps import apps
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError

from maud.modules.accounts import api as accounts_api
from maud.modules.onboarding.features.seed_environment.handler import (
    SeedEnvironmentCommand,
    execute,
)
from maud.modules.onboarding.features.seed_environment.schemas import SeedFile
from maud.modules.products import api as products_api
from maud.modules.providers.api import provider_names
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db

LOCAL_SEED = settings.BASE_DIR / "local-test" / "seed.json"
COUNTED = (
    ("entities", "Currency"),
    ("entities", "Country"),
    ("entities", "Entity"),
    ("assets", "Asset"),
    ("assets", "AssetPrice"),
    ("providers", "ServiceProvider"),
    ("products", "Product"),
    ("products", "Policy"),
    ("accounts", "PolicyAccount"),
    ("accounts", "FeeSchedule"),
    ("accounts", "CostPaymentAccount"),
    ("transactions", "CapitalMovementAccount"),
)


@pytest.fixture
def actor() -> User:
    return User.objects.create_user("seed-operator")


def local_seed() -> dict[str, Any]:
    return dict(json.loads(LOCAL_SEED.read_text()))


def run(actor: User, data: dict[str, Any], *, apply: bool = True) -> list[str]:
    report = execute(
        SeedEnvironmentCommand(actor_id=actor.pk, seed=SeedFile.model_validate(data), apply=apply)
    )
    return report.lines


def counts() -> dict[str, int]:
    return {model: apps.get_model(app, model).objects.count() for app, model in COUNTED}


def provider_roles(registration_number: str) -> list[str]:
    provider = apps.get_model("providers", "ServiceProvider").objects.get(
        entity__registration_number=registration_number
    )
    return sorted(provider.roles)


def test_seed_applies_registry_and_product_ready_for_operations(actor: User) -> None:
    """O arquivo do teste local deixa o produto ativo e aceitando operação."""
    lines = run(actor, local_seed())

    policy = products_api.policy_view_by_product_code("202611999901")
    assert policy is not None
    overview = products_api.policy_overviews(policy_id=policy.id)[0]
    assert overview.product_status == products_api.PRODUCT_ACTIVE
    assert overview.operation_blockers == ()
    assert "produto 202611999901: aceita operação" in lines
    assert provider_roles("TESTE-MAUD-0001") == ["ASSET_MANAGER", "STRUCTURER"]
    cash = apps.get_model("assets", "CashAsset").objects.values_list("currency_id", flat=True)
    assert set(cash) == {"USD", "EUR", "BRL"}


def test_seed_registers_assets_with_mcore_prices(actor: User) -> None:
    """Os ativos do teste entram como genéricos, com os preços de fim de mês copiados do mcore."""
    lines = run(actor, local_seed())

    prices = apps.get_model("assets", "AssetPrice").objects.filter(
        asset__identifiers__value="QQQ_US"
    )
    assert sorted(prices.values_list("price_date", "price")) == [
        (date(2026, 9, 30), Decimal("739.77")),
        (date(2026, 10, 30), Decimal("690.49")),
        (date(2026, 11, 30), Decimal("658.15")),
    ]
    assert "preços: 12 novos, 0 já existiam" in lines


def test_seed_run_twice_creates_nothing_new(actor: User) -> None:
    run(actor, local_seed())
    before = counts()

    lines = run(actor, local_seed())

    assert counts() == before
    assert "produto 202611999901: já existe (não mexi)" in lines
    assert not any("criado" in line for line in lines)


def test_seed_without_apply_reports_and_writes_nothing(actor: User) -> None:
    before = counts()

    lines = run(actor, local_seed(), apply=False)

    assert counts() == before
    assert "moeda USD: criado" in lines


def test_existing_record_with_different_data_is_reported_not_changed(actor: User) -> None:
    apps.get_model("entities", "Currency").objects.create(code="USD", name="Dolar", symbol="$")

    lines = run(actor, {"currencies": [{"code": "USD", "name": "Dólar", "symbol": "US$"}]})

    currency = apps.get_model("entities", "Currency").objects.get(code="USD")
    assert (currency.name, currency.symbol) == ("Dolar", "$")
    assert any(line.startswith("moeda USD: já existe, DIFERENTE") for line in lines)


def test_existing_product_is_left_untouched(actor: User) -> None:
    data = local_seed()
    run(actor, data)
    changed = copy.deepcopy(data)
    changed["products"][0]["setup"]["product"]["name"] = "Outro nome"

    run(actor, changed)

    product = apps.get_model("products", "Product").objects.get(code="202611999901")
    assert product.name == data["products"][0]["setup"]["product"]["name"]


def test_missing_role_is_added_extra_role_is_kept(actor: User) -> None:
    data = local_seed()
    data["products"] = []
    run(actor, data)
    custodian = next(item for item in data["companies"] if item["key"] == "custodian")
    custodian["roles"] = ["BROKER"]

    lines = run(actor, data)

    assert provider_roles("TESTE-CUST-0001") == ["BROKER", "CUSTODIAN"]
    assert "empresa Custodiante Teste: papel acrescentado (BROKER)" in lines


def test_unknown_actor_is_rejected_before_any_write() -> None:
    before = counts()

    with pytest.raises(CommandError, match="não existe"):
        call_command(
            "seed_environment",
            "--file",
            str(LOCAL_SEED),
            "--actor",
            "ninguem",
            "--apply",
            stdout=StringIO(),
        )

    assert counts() == before


def test_invalid_file_is_rejected_before_any_write(actor: User) -> None:
    data = local_seed()
    data["products"][0]["setup"]["policy"]["insurer_entity_id"] = "@unknown"
    before = counts()

    with pytest.raises(DomainError) as error:
        run(actor, data)

    assert error.value.code == "seed_file_invalid"
    assert counts() == before


def test_failure_midway_rolls_back_everything(actor: User) -> None:
    """A conta pede um custodiante que não tem o papel: a falha vem depois de gravar moedas."""
    data = local_seed()
    data["products"][0]["setup"]["accounts"][0]["custodian_id"] = "@insurer"
    before = counts()

    with pytest.raises(DomainError):
        run(actor, data)

    assert counts() == before


def test_command_prints_report_and_applies(actor: User) -> None:
    out = StringIO()

    call_command(
        "seed_environment",
        "--file",
        str(LOCAL_SEED),
        "--actor",
        actor.username,
        "--apply",
        stdout=out,
    )

    assert "produto 202611999901: aceita operação" in out.getvalue()
    assert "Gravado." in out.getvalue()


def test_seed_registers_asset_events_copied_from_mcore(actor: User) -> None:
    """Os dividendos dos ativos do teste entram como eventos liquidados, uma vez só."""
    run(actor, local_seed())
    lines = run(actor, local_seed())

    events = apps.get_model("assets", "AssetEvent").objects.filter(
        asset__identifiers__value="PIMCO_GIS_PGINC"
    )
    november = events.get(event_date=date(2026, 11, 27))
    assert events.count() == 3
    assert (november.event_type, november.event_status) == ("DIVIDEND", "SETTLED")
    assert (november.effective_settlement_date, november.gross_amount_per_unit) == (
        date(2026, 11, 30),
        Decimal("0.04959991"),
    )
    assert "evento PIMCO_GIS_PGINC DIVIDEND 2026-11-27: já existe" in lines


@pytest.mark.parametrize(
    ("code", "rates"),
    [
        (
            "202611999902",
            {"Seguradora Teste": "0", "Custodiante Teste": "0", "Maud (teste)": "0.6"},
        ),
        (
            "202611999903",
            {"Seguradora Teste": "0.2", "Custodiante Teste": "0.2", "Maud (teste)": "0.2"},
        ),
    ],
)
def test_seed_registers_the_cost_of_each_provider(
    actor: User, code: str, rates: dict[str, str]
) -> None:
    """Os dois testes de custo: 0,6% só da Maud e 0,2% para cada prestador."""
    run(actor, local_seed())

    policy = products_api.policy_view_by_product_code(code)
    assert policy is not None
    rules = accounts_api.cost_rules_on(policy.id, date(2026, 11, 3))
    names = provider_names([rule.provider_id for rule in rules])
    assert {names[rule.provider_id]: rule.variable_rate_pct for rule in rules} == {
        name: Decimal(rate) for name, rate in rates.items()
    }
    assert {(rule.rate_convention, rule.day_count_basis) for rule in rules} == {
        ("EXPONENTIAL", 252)
    }
