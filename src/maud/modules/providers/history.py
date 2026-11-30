"""Histórico append-only do prestador: a slice grava a linha na mesma transação da alteração."""

from uuid import UUID

from maud.modules.providers.models import ProviderChange, ServiceProvider
from maud.shared.clock import get_clock


def provider_snapshot(provider: ServiceProvider) -> dict[str, object]:
    return {
        "roles": sorted(provider.roles),
        "swift_bic": provider.swift_bic,
        "notes": provider.notes,
    }


def changed_fields(before: dict[str, object], after: dict[str, object]) -> dict[str, list[object]]:
    """{campo: [antes, depois]} só do que mudou; campo novo vem de None."""
    names = list(dict.fromkeys([*before, *after]))
    return {
        name: [before.get(name), after.get(name)]
        for name in names
        if before.get(name) != after.get(name)
    }


def record_provider_change(
    *,
    provider_id: UUID,
    action: str,
    changes: dict[str, list[object]],
    actor_id: int,
    reason: str = "",
) -> None:
    ProviderChange.objects.create(
        provider_id=provider_id,
        action=action,
        changes=changes,
        reason=reason.strip(),
        changed_by_id=actor_id,
        changed_at=get_clock().now(),
    )
