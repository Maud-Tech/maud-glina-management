"""Mantém um único ativo de caixa para cada moeda cadastrada.

A criação/atualização é síncrona com o cadastro da moeda e idempotente. O preenchimento
após `migrate` cobre moedas existentes sem criar migration de dados.
"""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from django.db import transaction

from maud.modules.assets.models import Asset, CashAsset
from maud.modules.entities.api import reference_queryset
from maud.shared.errors import NotFoundError


@dataclass(frozen=True)
class SynchronizeCurrencyCashAssetCommand:
    currency_code: str


@dataclass(frozen=True)
class CashAssetSyncResult:
    asset_id: UUID
    created: bool


@transaction.atomic
def execute(command: SynchronizeCurrencyCashAssetCommand) -> CashAssetSyncResult:
    # 1. Serializa a sincronização pela própria moeda.
    currency = (
        reference_queryset("currency").select_for_update().filter(pk=command.currency_code).first()
    )
    if currency is None:
        raise NotFoundError("Moeda não encontrada.")

    # 2. Reutiliza o vínculo existente ou cria o par Asset/CashAsset.
    cash = CashAsset.objects.select_related("asset").filter(currency_id=currency.pk).first()
    status = Asset.Status.ACTIVE if currency.active else Asset.Status.INACTIVE
    if cash is None:
        asset = Asset.objects.create(
            asset_family=Asset.Family.CASH,
            name=currency.name,
            short_name=currency.pk,
            currency_id=currency.pk,
            market_type=Asset.MarketType.NOT_APPLICABLE,
            status=status,
        )
        CashAsset.objects.create(asset=asset, currency_id=currency.pk)
        return CashAssetSyncResult(asset_id=asset.id, created=True)

    # 3. A moeda é a fonte dos campos cadastrais do ativo de caixa.
    asset = cash.asset
    asset.asset_family = Asset.Family.CASH
    asset.name = currency.name
    asset.short_name = currency.pk
    asset.currency_id = currency.pk
    asset.market_type = Asset.MarketType.NOT_APPLICABLE
    asset.status = status
    asset.save(
        update_fields=[
            "asset_family",
            "name",
            "short_name",
            "currency",
            "market_type",
            "status",
            "updated_at",
        ]
    )
    return CashAssetSyncResult(asset_id=asset.id, created=False)


def synchronize_all() -> int:
    codes = tuple(reference_queryset("currency").values_list("pk", flat=True))
    for code in codes:
        execute(SynchronizeCurrencyCashAssetCommand(currency_code=code))
    return len(codes)


def currency_saved(currency_code: str) -> None:
    execute(SynchronizeCurrencyCashAssetCommand(currency_code=currency_code))


def synchronize_after_migrate(**_kwargs: Any) -> None:
    synchronize_all()
