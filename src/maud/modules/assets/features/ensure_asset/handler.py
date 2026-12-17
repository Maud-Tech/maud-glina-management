"""Garantir ativos, preços e eventos: cria o que falta e nunca altera. Slice de COMANDO.

Usada pelo cadastro básico de um ambiente (`onboarding.seed_environment`), que roda de novo sem
duplicar nada, inclusive em produção.

Passo a passo:
    1. ativo: procura pelo identificador (tipo + valor). Achou: só compara nome, nome curto,
       família e moeda. Não achou: grava pelo formulário e pela slice da tela
       (`save_registration`), com o identificador como principal
    2. preços: os que já existem (ativo, data, tipo) só são comparados; os que faltam entram
       todos juntos pela importação de preços (`import_asset_prices`)
    3. eventos de renda já pagos: chave = ativo, tipo e Data COM. Achou: só compara a revisão
       vigente. Não achou: grava pelo formulário da tela

Erros: os do formulário da tela (`ValidationError`) e `PriceImportError` da importação.
"""

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError

from maud.modules.assets.features.import_asset_prices.handler import PriceRow
from maud.modules.assets.features.import_asset_prices.handler import (
    execute as import_asset_prices,
)
from maud.modules.assets.features.save_registration.handler import SaveRegistrationCommand
from maud.modules.assets.features.save_registration.handler import (
    execute as save_registration,
)
from maud.modules.assets.models import Asset, AssetEvent, AssetIdentifier, AssetPrice
from maud.modules.assets.registrations import registration_forms

IDENTIFIER_RIGHTS = {"view": True, "add": True, "change": False, "delete": False}


@dataclass(frozen=True)
class AssetData:
    identifier_type: str
    identifier: str
    name: str
    short_name: str
    currency: str
    market_type: str
    asset_family: str = Asset.Family.GENERIC
    generic_type: str = ""
    description: str = ""
    raw_data: dict[str, Any] | None = None


@dataclass(frozen=True)
class PriceData:
    identifier_type: str
    identifier: str
    price_date: date
    price: Decimal
    currency: str
    price_type: str = AssetPrice.Type.MKT


@dataclass(frozen=True)
class EventData:
    """Evento de renda já pago; a data de reconhecimento fica para a regra do processamento."""

    identifier_type: str
    identifier: str
    event_type: str
    event_date: date
    effective_settlement_date: date
    gross_amount_per_unit: Decimal
    currency: str


@dataclass(frozen=True)
class EnsuredAsset:
    id: str
    created: bool
    differences: tuple[str, ...] = ()


@dataclass(frozen=True)
class EnsuredPrices:
    created: int
    existing: int
    differences: tuple[str, ...] = ()


def _form_errors(bundle: Any) -> str:
    errors = {**bundle.main.errors}
    if bundle.detail is not None:
        errors.update(bundle.detail.errors)
    if bundle.identifiers is not None:
        for form in bundle.identifiers.forms:
            errors.update({f"identificador {name}": items for name, items in form.errors.items()})
        errors.update({"identificadores": bundle.identifiers.non_form_errors()})
    return "; ".join(f"{name}: {' '.join(items)}" for name, items in errors.items() if items)


def ensure_asset(asset: AssetData, actor_id: int) -> EnsuredAsset:
    # 1. Chave: identificador
    found = (
        AssetIdentifier.objects.select_related("asset")
        .filter(identifier_type=asset.identifier_type, value=asset.identifier)
        .first()
    )
    if found is not None:
        current = found.asset
        wanted = {
            "name": asset.name,
            "short_name": asset.short_name,
            "asset_family": asset.asset_family,
            "currency_id": asset.currency,
        }
        differences = tuple(
            f"{name}: gravado {getattr(current, name)!r}, arquivo {value!r}"
            for name, value in wanted.items()
            if str(getattr(current, name)) != str(value)
        )
        return EnsuredAsset(str(current.pk), False, differences)
    if asset.asset_family != Asset.Family.GENERIC:
        raise ValidationError("Cadastro automático só de ativo genérico (família GENERIC).")
    data = {
        "main-name": asset.name,
        "main-short_name": asset.short_name,
        "main-currency": asset.currency,
        "main-market_type": asset.market_type,
        "main-description": asset.description,
        "main-status": Asset.Status.ACTIVE,
        "main-metadata": "{}",
        "detail-generic_type": asset.generic_type,
        "detail-raw_data": json.dumps(asset.raw_data or {"identifier": asset.identifier}),
        "detail-normalization_status": "PENDING",
        "identifiers-TOTAL_FORMS": "1",
        "identifiers-INITIAL_FORMS": "0",
        "identifiers-0-identifier_type": asset.identifier_type,
        "identifiers-0-value": asset.identifier,
        "identifiers-0-is_primary": "on",
    }
    bundle = registration_forms(
        "assets", data=data, variant=asset.asset_family, identifier_rights=IDENTIFIER_RIGHTS
    )
    if not bundle.is_valid():
        raise ValidationError(f"ativo {asset.identifier}: {_form_errors(bundle)}")
    response = save_registration(
        SaveRegistrationCommand(
            bundle=bundle,
            key=f"seed:asset:{asset.identifier_type}:{asset.identifier}",
            user_id=str(actor_id),
            payload=data,
        )
    )
    return EnsuredAsset(response.id, True)


def ensure_prices(prices: tuple[PriceData, ...]) -> EnsuredPrices:
    # 2. Existentes só comparados; os que faltam entram juntos pela importação
    assets = {
        (item_type, value): asset_id
        for item_type, value, asset_id in AssetIdentifier.objects.filter(
            identifier_type__in={item.identifier_type for item in prices},
            value__in={item.identifier for item in prices},
        ).values_list("identifier_type", "value", "asset_id")
    }
    stored = {
        (asset_id, price_date, price_type): price
        for asset_id, price_date, price_type, price in AssetPrice.objects.filter(
            asset_id__in=set(assets.values()),
            price_date__in={item.price_date for item in prices},
        ).values_list("asset_id", "price_date", "price_type", "price")
    }
    missing: list[PriceRow] = []
    differences: list[str] = []
    existing = 0
    for number, item in enumerate(prices, start=1):
        asset_id = assets.get((item.identifier_type, item.identifier))
        current = (
            None if asset_id is None else stored.get((asset_id, item.price_date, item.price_type))
        )
        if current is None:
            missing.append(
                PriceRow(
                    row_number=number,
                    identifier_type=item.identifier_type,
                    identifier=item.identifier,
                    price_date=item.price_date,
                    price_type=item.price_type,
                    price=item.price,
                    currency=item.currency,
                )
            )
            continue
        existing += 1
        if current != item.price:
            differences.append(
                f"preço {item.identifier} {item.price_date.isoformat()} {item.price_type}: "
                f"gravado {current}, arquivo {item.price}"
            )
    created = import_asset_prices(tuple(missing)) if missing else 0
    return EnsuredPrices(created, existing, tuple(differences))


def ensure_event(event: EventData, actor_id: int) -> EnsuredAsset:
    # 3. Chave: ativo, tipo e Data COM
    asset_id = (
        AssetIdentifier.objects.filter(
            identifier_type=event.identifier_type, value=event.identifier
        )
        .values_list("asset_id", flat=True)
        .first()
    )
    if asset_id is None:
        raise ValidationError(f"evento: ativo {event.identifier} não cadastrado.")
    found = (
        AssetEvent.objects.filter(
            asset_id=asset_id, event_type=event.event_type, event_date=event.event_date
        )
        .order_by("-version", "-created_at")
        .first()
    )
    if found is not None:
        wanted = {
            "effective_settlement_date": event.effective_settlement_date,
            "gross_amount_per_unit": event.gross_amount_per_unit,
            "currency_id": event.currency,
            "event_status": AssetEvent.Status.SETTLED,
        }
        differences = tuple(
            f"{name}: gravado {getattr(found, name)}, arquivo {value}"
            for name, value in wanted.items()
            if getattr(found, name) != value
        )
        return EnsuredAsset(str(found.pk), False, differences)
    data = {
        "main-asset": str(asset_id),
        "main-event_type": event.event_type,
        "main-event_date": event.event_date.isoformat(),
        "main-effective_settlement_date": event.effective_settlement_date.isoformat(),
        "main-gross_amount_per_unit": str(event.gross_amount_per_unit),
        "main-currency": event.currency,
        "main-event_status": AssetEvent.Status.SETTLED.value,
        "main-metadata": "{}",
    }
    bundle = registration_forms("events", data=data)
    if not bundle.is_valid():
        raise ValidationError(f"evento de {event.identifier}: {_form_errors(bundle)}")
    response = save_registration(
        SaveRegistrationCommand(
            bundle=bundle,
            key=(
                f"seed:event:{event.identifier_type}:{event.identifier}:{event.event_type}"
                f":{event.event_date}"
            ),
            user_id=str(actor_id),
            payload=data,
        )
    )
    return EnsuredAsset(response.id, True)
