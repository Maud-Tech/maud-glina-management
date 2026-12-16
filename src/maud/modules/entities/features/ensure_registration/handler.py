"""Garantir moeda, país e empresa: cria o que falta, nunca altera o que já existe. Slice de COMANDO.

Usada pelo cadastro básico de um ambiente (`onboarding.seed_environment`), que precisa rodar de
novo sem duplicar nada, inclusive em produção.

Passo a passo:
    1. procura pela chave natural: moeda e país pelo código; empresa pelo país e número de registro
    2. achou: compara os campos pedidos com os gravados e devolve as diferenças, sem gravar nada
    3. não achou: grava pelo mesmo formulário e pela mesma slice da tela (`save_registration`)

Erros: os do formulário da tela, como `ValidationError` (ex.: país sem moeda cadastrada).
"""

from dataclasses import dataclass
from typing import Any

from django.core.exceptions import ValidationError

from maud.modules.entities.features.save_registration.handler import (
    SaveRegistrationCommand,
)
from maud.modules.entities.features.save_registration.handler import (
    execute as save_registration,
)
from maud.modules.entities.models import Country, Currency, Entity
from maud.modules.entities.registrations import registration_forms


@dataclass(frozen=True)
class EnsuredRegistration:
    id: str
    created: bool
    differences: tuple[str, ...] = ()


@dataclass(frozen=True)
class CompanyData:
    display_name: str
    legal_name: str
    registration_country: str
    registration_number: str
    trading_name: str = ""
    incorporation_country: str = ""
    sector: str = ""


def _differences(record: Any, wanted: dict[str, Any]) -> tuple[str, ...]:
    found = []
    for name, value in wanted.items():
        current = getattr(record, name)
        if str(current) != str(value):
            found.append(f"{name}: gravado {current!r}, arquivo {value!r}")
    return tuple(found)


def _save(resource: str, data: dict[str, str], actor_id: int, key: str, variant: str = "") -> str:
    bundle = registration_forms(resource, data=data, variant=variant)
    if not bundle.is_valid():
        # A tela mostra os erros ao lado dos campos; aqui eles vão na mensagem.
        errors = {**bundle.main.errors}
        if bundle.detail is not None:
            errors.update(bundle.detail.errors)
        details = "; ".join(f"{name}: {' '.join(items)}" for name, items in errors.items())
        raise ValidationError(f"{resource}: {details}")
    response = save_registration(
        SaveRegistrationCommand(bundle=bundle, key=key, user_id=str(actor_id), payload=data)
    )
    return response.id


def ensure_currency(code: str, name: str, symbol: str, actor_id: int) -> EnsuredRegistration:
    # 1. Chave: código
    current = Currency.objects.filter(code=code).first()
    if current is not None:
        # 2. Existe: só compara
        return EnsuredRegistration(
            code, False, _differences(current, {"name": name, "symbol": symbol})
        )
    # 3. Cria pela slice da tela (o ativo de caixa nasce junto)
    data = {"main-code": code, "main-name": name, "main-symbol": symbol, "main-active": "on"}
    return EnsuredRegistration(_save("currencies", data, actor_id, f"seed:currency:{code}"), True)


def ensure_country(code: str, name: str, currency: str, actor_id: int) -> EnsuredRegistration:
    current = Country.objects.filter(code=code).first()
    if current is not None:
        return EnsuredRegistration(
            code, False, _differences(current, {"name": name, "currency_id": currency})
        )
    data = {"main-code": code, "main-name": name, "main-currency": currency}
    return EnsuredRegistration(_save("countries", data, actor_id, f"seed:country:{code}"), True)


def ensure_company(company: CompanyData, actor_id: int) -> EnsuredRegistration:
    current = (
        Entity.objects.select_related("company_details")
        .filter(
            registration_country_id=company.registration_country,
            registration_number=company.registration_number,
        )
        .first()
    )
    incorporation = company.incorporation_country or company.registration_country
    if current is not None:
        if current.entity_kind != Entity.Kind.COMPANY:
            return EnsuredRegistration(
                str(current.pk), False, ("entity_kind: gravado como pessoa física",)
            )
        details = current.company_details
        return EnsuredRegistration(
            str(current.pk),
            False,
            _differences(current, {"display_name": company.display_name})
            + _differences(
                details,
                {
                    "legal_name": company.legal_name,
                    "trading_name": company.trading_name,
                    "incorporation_country_id": incorporation,
                    "sector": company.sector,
                },
            ),
        )
    data = {
        "main-display_name": company.display_name,
        "main-registration_country": company.registration_country,
        "main-registration_number": company.registration_number,
        "detail-legal_name": company.legal_name,
        "detail-trading_name": company.trading_name,
        "detail-incorporation_country": incorporation,
        "detail-sector": company.sector,
    }
    key = f"seed:company:{company.registration_country}:{company.registration_number}"
    return EnsuredRegistration(
        _save("people", data, actor_id, key, variant=Entity.Kind.COMPANY), True
    )
