"""Apoio às telas do módulo: rótulos, resumo do custo, exemplo de cálculo e histórico.

Só leitura.
"""

from decimal import Decimal
from typing import Any

from maud.modules.accounts.features.list_account_history.handler import AccountHistoryEntry
from maud.modules.accounts.models import AccountChange, FeeSchedule, PolicyAccount
from maud.modules.providers.api import role_label
from maud.shared.formatting import EMPTY, moment, money, number, trimmed

STATUS = dict(PolicyAccount.Status.choices)
STATUS_STYLE = {"DRAFT": "draft", "ACTIVE": "active", "INACTIVE": "inactive", "CLOSED": "closed"}
TYPES = dict(PolicyAccount.TYPES)
EXECUTORS = dict(PolicyAccount.EXECUTORS)
CHANNELS = dict(PolicyAccount.CHANNELS)
SOURCES = dict(PolicyAccount.SOURCES)
FREQUENCIES = dict(PolicyAccount.FREQUENCIES)
IDENTIFIERS = dict(PolicyAccount.IDENTIFIERS)
PERIODS = dict(FeeSchedule.PERIODS)
CONVENTIONS = dict(FeeSchedule.CONVENTIONS)
BASES = dict(FeeSchedule.BASES)
ACCRUALS = dict(FeeSchedule.ACCRUALS)
PERIOD_SHORT = {"MONTHLY": "mês", "QUARTERLY": "trimestre", "ANNUAL": "ano"}
EXAMPLE_BALANCE = Decimal("10000000")

FIELD_LABELS = {
    "account_type": "tipo",
    "external_id": "número da conta",
    "custodian": "custodiante",
    "broker": "corretora",
    "currency": "moeda",
    "executed_by": "quem executa",
    "order_channel": "canal das ordens",
    "effective_from": "vigência",
    "effective_until": "fim da vigência",
    "status": "status",
    "cash_account_id": "conta de caixa",
    "statement_source": "origem do extrato",
    "statement_frequency": "frequência do extrato",
    "asset_identifier": "identificador dos ativos",
    "notes": "observações",
    "provider": "quem cobra",
    "version": "versão",
    "minimum_amount": "mínimo",
    "fixed_amount": "fixo",
    "fixed_period": "período do fixo",
    "variable_rate_pct": "variável (% a.a.)",
    "rate_convention": "convenção",
    "day_count_basis": "base de dias",
    "calculation_base": "sobre",
    "accrual_frequency": "provisão",
    "billing_frequency": "cobrança",
    "prorate_partial_periods": "proporcional",
    "accrual_day_of_month": "dia da provisão",
    "role": "papel",
    "exit_date": "data de saída",
}
VALUE_LABELS: dict[str, str] = {
    **STATUS,
    **TYPES,
    **EXECUTORS,
    **CHANNELS,
    **SOURCES,
    **FREQUENCIES,
    **IDENTIFIERS,
    **CONVENTIONS,
    **BASES,
}
OBJECT_LABELS = dict(AccountChange.ObjectType.choices)
ACTION_LABELS = dict(AccountChange.Action.choices)


def rate(value: Decimal | None) -> str:
    return EMPTY if value is None else f"{trimmed(value) or '0'}% a.a."


def fee_summary(fee: FeeSchedule | Any) -> str:
    """Uma linha: "mínimo USD 500,00 ou 0,08% a.a. · fixo USD 150,00/mês"."""
    currency = fee.currency if isinstance(fee.currency, str) else fee.currency_id
    parts = []
    if fee.variable_rate_pct is not None:
        variable = rate(fee.variable_rate_pct)
        if fee.minimum_amount is not None:
            variable = f"mínimo {money(currency, fee.minimum_amount)} ou {variable}"
        parts.append(variable)
    if fee.fixed_amount is not None:
        parts.append(
            f"fixo {money(currency, fee.fixed_amount)}/{PERIOD_SHORT.get(fee.fixed_period, '')}"
        )
    return " · ".join(parts) or EMPTY


def fee_details(fee: FeeSchedule | Any) -> str:
    """Como o variável é calculado: "linear, base 252, sobre valor de mercado, provisão diária"."""
    if fee.variable_rate_pct is None:
        return f"cobrança {PERIODS.get(fee.billing_frequency, '').lower()}"
    convention = CONVENTIONS.get(fee.rate_convention, "").split(" (")[0].lower()
    accrual = ACCRUALS.get(fee.accrual_frequency, "").lower()
    if fee.accrual_day_of_month:
        accrual = f"{accrual} (dia {fee.accrual_day_of_month})"
    return (
        f"{convention}, base {fee.day_count_basis}, sobre "
        f"{BASES.get(fee.calculation_base, '').lower()}, provisão {accrual}"
    )


def daily_example(rate_pct: Decimal | None, basis: int, currency: str) -> dict[str, str] | None:
    """Custo de um dia sobre 10 milhões, nas duas convenções (só para a pessoa conferir a taxa)."""
    if rate_pct is None or rate_pct <= 0:
        return None
    yearly = rate_pct / 100
    linear = EXAMPLE_BALANCE * yearly / basis
    compound = EXAMPLE_BALANCE * (((1 + yearly).ln() / basis).exp() - 1)
    return {
        "balance": money(currency, EXAMPLE_BALANCE),
        "rate": trimmed(rate_pct),
        "basis": str(basis),
        "linear": money(currency, linear),
        "exponential": money(currency, compound),
    }


def history_value(field: str, value: Any, names: dict[str, str]) -> str:
    if value is None or value == "":
        return EMPTY
    if isinstance(value, bool):
        return "sim" if value else "não"
    text = str(value)
    if field in {"custodian", "broker", "provider"}:
        return names.get(text, text)
    if field in {"minimum_amount", "fixed_amount"}:
        return number(Decimal(text))
    if field == "variable_rate_pct":
        return rate(Decimal(text))
    if field in {"fixed_period", "billing_frequency"}:
        return PERIODS.get(text, text)
    if field == "accrual_frequency":
        return ACCRUALS.get(text, text)
    if field == "role":
        return role_label(text)
    if text in VALUE_LABELS:
        return VALUE_LABELS[text]
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        return f"{text[8:10]}/{text[5:7]}/{text[0:4]}"
    return text


def history_rows(entries: list[AccountHistoryEntry], names: dict[str, str]) -> list[dict[str, Any]]:
    rows = []
    for entry in entries:
        date_text, time_text = moment(entry.changed_at)
        subject = OBJECT_LABELS.get(entry.object_type, entry.object_type)
        version = entry.changes.get("version", [None, None])[1]
        if entry.object_type == AccountChange.ObjectType.FEE_SCHEDULE and version:
            subject = f"Custo v{version}"
        if entry.object_type == AccountChange.ObjectType.SERVICE_LINK:
            provider = entry.changes.get("provider", [None, None])
            subject = f"Prestador {names.get(str(provider[1] or provider[0]), '')}".strip()
        rows.append(
            {
                "date": date_text,
                "time": time_text,
                "who": entry.changed_by,
                "subject": subject,
                "action": ACTION_LABELS.get(entry.action, entry.action),
                "reason": entry.reason,
                "changes": [
                    {
                        "field": FIELD_LABELS.get(field, field),
                        "before": history_value(field, pair[0], names),
                        "after": history_value(field, pair[1], names),
                    }
                    for field, pair in entry.changes.items()
                    if field != "version"
                ],
            }
        )
    return rows
