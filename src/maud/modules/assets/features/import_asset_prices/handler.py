"""Importação atômica de preços de ativos já validados na fronteira XLSX."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db import transaction

from maud.modules.assets.models import AssetIdentifier, AssetPrice
from maud.modules.entities.api import reference_queryset


@dataclass(frozen=True)
class PriceRow:
    row_number: int
    identifier_type: str
    identifier: str
    price_date: date
    price_type: str
    price: Decimal
    currency: str


class PriceImportError(Exception):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("Arquivo de preços inválido.")
        self.errors = errors


@transaction.atomic
def execute(rows: tuple[PriceRow, ...]) -> int:
    errors: list[str] = []
    identifier_types = set(AssetIdentifier.Type.values)
    price_types = set(AssetPrice.Type.values)
    currencies = set(
        reference_queryset("currency")
        .filter(code__in={row.currency for row in rows})
        .values_list("code", flat=True)
    )
    identifiers = {
        (item.identifier_type, item.value): item.asset
        for item in AssetIdentifier.objects.select_related("asset").filter(
            identifier_type__in={row.identifier_type for row in rows},
            value__in={row.identifier for row in rows},
        )
    }
    keys: set[tuple[object, date, str]] = set()
    records: list[AssetPrice] = []
    record_rows: list[int] = []
    for row in rows:
        prefix = f"Linha {row.row_number}:"
        if row.identifier_type not in identifier_types:
            errors.append(f"{prefix} tipo de identificador inválido.")
        asset = identifiers.get((row.identifier_type, row.identifier))
        if asset is None:
            errors.append(f"{prefix} ativo não encontrado pelo identificador informado.")
        if row.price_type not in price_types:
            errors.append(f"{prefix} tipo de preço inválido.")
        if row.currency not in currencies:
            errors.append(f"{prefix} moeda não cadastrada.")
        if not row.price.is_finite():
            errors.append(f"{prefix} preço deve ser um número finito.")
        elif row.price < 0:
            errors.append(f"{prefix} preço não pode ser negativo.")
        if (
            asset is not None
            and row.price_type == AssetPrice.Type.CURVE
            and asset.asset_family != "DEBT"
        ):
            errors.append(f"{prefix} preço de curva é exclusivo de instrumentos de dívida.")
        if asset is None or row.price_type not in price_types or row.currency not in currencies:
            continue
        key = (asset.id, row.price_date, row.price_type)
        if key in keys:
            errors.append(f"{prefix} ativo, data e tipo estão duplicados no arquivo.")
            continue
        keys.add(key)
        records.append(
            AssetPrice(
                asset=asset,
                price_date=row.price_date,
                price_type=row.price_type,
                price=row.price,
                currency_id=row.currency,
            )
        )
        record_rows.append(row.row_number)
    existing = set(
        AssetPrice.objects.filter(
            asset_id__in={record.asset_id for record in records},
            price_date__in={record.price_date for record in records},
            price_type__in={record.price_type for record in records},
        ).values_list("asset_id", "price_date", "price_type")
    )
    for row_number, record in zip(record_rows, records, strict=True):
        if (record.asset_id, record.price_date, record.price_type) in existing:
            errors.append(f"Linha {row_number}: já existe preço para este ativo, data e tipo.")
    if errors:
        raise PriceImportError(errors)
    AssetPrice.objects.bulk_create(records)
    return len(records)
