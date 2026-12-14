"""Fachada pública do módulo assets.

Funções aqui recebem e devolvem tipos simples (nunca models do ORM).
Mudar uma assinatura deste arquivo é mudança de contrato entre frentes: combine antes.
"""

from dataclasses import dataclass
from uuid import UUID

from maud.modules.assets.models import Asset, AssetClassification, Fund


@dataclass(frozen=True)
class AssetIdentifierView:
    type: str
    value: str
    is_primary: bool


@dataclass(frozen=True)
class AssetView:
    id: UUID
    name: str
    short_name: str
    family: str
    currency: str
    is_open_ended_fund: bool
    identifiers: tuple[AssetIdentifierView, ...]


def asset_options() -> tuple[AssetView, ...]:
    """Ativos ativos, ordenados para seletores operacionais de outros módulos."""
    asset_ids = set(Asset.objects.filter(status=Asset.Status.ACTIVE).values_list("id", flat=True))
    views = asset_views(asset_ids)
    return tuple(sorted(views.values(), key=lambda item: (item.short_name, item.name)))


def asset_views(asset_ids: set[UUID]) -> dict[UUID, AssetView]:
    """Cadastros dos ativos pedidos, indexados por ID e sem expor ORM."""
    assets = Asset.objects.filter(id__in=asset_ids).prefetch_related("identifiers")
    open_ended_fund_ids = set(
        Fund.objects.filter(asset_id__in=asset_ids, open_ended=True).values_list(
            "asset_id", flat=True
        )
    )
    return {
        asset.id: AssetView(
            id=asset.id,
            name=asset.name,
            short_name=asset.short_name,
            family=asset.asset_family,
            currency=asset.currency_id,
            is_open_ended_fund=asset.id in open_ended_fund_ids,
            identifiers=tuple(
                AssetIdentifierView(
                    type=identifier.identifier_type,
                    value=identifier.value,
                    is_primary=identifier.is_primary,
                )
                for identifier in sorted(
                    asset.identifiers.all(), key=lambda item: (item.identifier_type, item.value)
                )
            ),
        )
        for asset in assets
    }


def asset_class_codes() -> frozenset[str]:
    """Códigos das classes de ativo (ex.: EQUITY, FIXED_INCOME), para regras de outros módulos."""
    return frozenset(AssetClassification.AssetClass.values)


def asset_class_choices() -> tuple[tuple[str, str], ...]:
    """Classes de ativo com o rótulo das telas (ex.: ("EQUITY", "Renda variável")), na ordem."""
    return tuple((str(code), str(label)) for code, label in AssetClassification.AssetClass.choices)
