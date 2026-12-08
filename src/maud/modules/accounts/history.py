"""Histórico append-only das contas e tabelas de custo: gravado na mesma transação da alteração."""

from datetime import timedelta
from uuid import UUID

from maud.modules.accounts.models import AccountChange, FeeSchedule, PolicyAccount, PolicyProvider
from maud.shared.clock import get_clock

FEE_FIELDS = (
    "provider_id",
    "version",
    "effective_from",
    "currency_id",
    "minimum_amount",
    "fixed_amount",
    "fixed_period",
    "variable_rate_pct",
    "rate_convention",
    "day_count_basis",
    "calculation_base",
    "accrual_frequency",
    "billing_frequency",
    "prorate_partial_periods",
    "accrual_day_of_month",
)


def account_snapshot(account: PolicyAccount) -> dict[str, object]:
    return {
        "account_type": account.account_type,
        "external_id": account.external_id,
        "custodian": str(account.custodian_id),
        "broker": str(account.broker_id) if account.broker_id else None,
        "currency": account.currency_id,
        "executed_by": account.executed_by,
        "order_channel": account.order_channel,
        "effective_from": account.effective_from,
        "effective_until": account.effective_until,
        "status": account.status,
        "cash_account_id": account.cash_account_id,
        "statement_source": account.statement_source,
        "statement_frequency": account.statement_frequency,
        "asset_identifier": account.asset_identifier,
        "notes": account.notes,
    }


def fee_snapshot(fee: FeeSchedule) -> dict[str, object]:
    snapshot = {name.removesuffix("_id"): getattr(fee, name) for name in FEE_FIELDS}
    snapshot["provider"] = str(fee.provider_id)
    return snapshot


def link_snapshot(link: PolicyProvider) -> dict[str, object]:
    return {"provider": str(link.provider_id), "role": link.role}


def changed_fields(before: dict[str, object], after: dict[str, object]) -> dict[str, list[object]]:
    """{campo: [antes, depois]} só do que mudou; campo vazio no registro novo fica de fora."""
    names = list(dict.fromkeys([*before, *after]))
    return {
        name: [before.get(name), after.get(name)]
        for name in names
        if before.get(name) != after.get(name)
    }


def as_created(snapshot: dict[str, object]) -> dict[str, list[object]]:
    return {
        name: [None, value] for name, value in snapshot.items() if value is not None and value != ""
    }


def record_change(
    *,
    policy_id: UUID,
    object_type: str,
    object_id: UUID,
    action: str,
    changes: dict[str, list[object]],
    actor_id: int | None,
    account_id: UUID | None = None,
    reason: str = "",
) -> None:
    # Ordem de gravação = ordem do histórico: nunca no mesmo instante (ou antes) do último registro
    # da apólice (relógio fixo nos testes, relógios fora de ordem entre máquinas).
    now = get_clock().now()
    last = (
        AccountChange.objects.filter(policy_id=policy_id)
        .order_by("-changed_at")
        .values_list("changed_at", flat=True)
        .first()
    )
    if last is not None and now <= last:
        now = last + timedelta(microseconds=1)
    AccountChange.objects.create(
        policy_id=policy_id,
        account_id=account_id,
        object_type=object_type,
        object_id=object_id,
        action=action,
        changes=changes,
        reason=reason.strip(),
        changed_by_id=actor_id,
        changed_at=now,
    )
