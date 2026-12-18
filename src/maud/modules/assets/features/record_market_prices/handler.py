"""Gravar preços de fontes automáticas (câmbio e índices). Slice de COMANDO.

Usada pela rotina diária de cotações (`integration.import_market_prices`). Chave: ativo, data e
tipo. O que falta entra; o que já existe nunca é alterado, só comparado (diferença vira aviso).

Passo a passo:
    1. valida preço finito e não negativo e moeda cadastrada (`ValueError` sem gravar nada)
    2. separa os preços que já existem (ativo, data, tipo) e compara o valor
    3. grava os que faltam numa transação só
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from django.db import transaction

from maud.modules.assets.models import AssetPrice
from maud.modules.entities.api import reference_queryset


@dataclass(frozen=True)
class MarketPrice:
    asset_id: UUID
    price_date: date
    price: Decimal
    currency: str
    price_type: str = AssetPrice.Type.MKT


@dataclass(frozen=True)
class RecordedPrices:
    created: int
    existing: int
    differences: tuple[str, ...] = ()


@transaction.atomic
def execute(prices: tuple[MarketPrice, ...]) -> RecordedPrices:
    # 1. Validação: nada é gravado se uma linha for inválida
    currencies = set(
        reference_queryset("currency")
        .filter(code__in={item.currency for item in prices})
        .values_list("code", flat=True)
    )
    for item in prices:
        if not item.price.is_finite() or item.price < 0:
            raise ValueError(f"preço inválido para {item.asset_id} em {item.price_date}")
        if item.currency not in currencies:
            raise ValueError(f"moeda não cadastrada: {item.currency}")

    # 2. Existentes só comparados
    stored = {
        (asset_id, price_date, price_type): price
        for asset_id, price_date, price_type, price in AssetPrice.objects.filter(
            asset_id__in={item.asset_id for item in prices},
            price_date__in={item.price_date for item in prices},
        ).values_list("asset_id", "price_date", "price_type", "price")
    }
    missing: dict[tuple[UUID, date, str], MarketPrice] = {}
    differences: list[str] = []
    existing = 0
    for item in prices:
        key = (item.asset_id, item.price_date, item.price_type)
        current = stored.get(key)
        if current is None:
            missing.setdefault(key, item)
            continue
        existing += 1
        if current != item.price:
            differences.append(
                f"preço {item.asset_id} {item.price_date.isoformat()} {item.price_type}: "
                f"gravado {current}, fonte {item.price}"
            )

    # 3. Os que faltam entram juntos
    AssetPrice.objects.bulk_create(
        [
            AssetPrice(
                asset_id=item.asset_id,
                price_date=item.price_date,
                price=item.price,
                currency_id=item.currency,
                price_type=item.price_type,
            )
            for item in missing.values()
        ],
        ignore_conflicts=True,
    )
    return RecordedPrices(len(missing), existing, tuple(differences))
