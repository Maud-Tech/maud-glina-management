"""Painel operacional: transforma os números do `accounts.api.operations_panel` em tela.

Só apresentação; a conta é do módulo accounts. Regra de escrita da tela: pouco texto, o número e
o gráfico falam; cada gráfico na forma da sua pergunta; legenda nunca é cortada (quebra linha).
Rentabilidade: sem fechamento, estado vazio; em desenvolvimento, com `PANEL_DEMO_RETURNS`, dados
de exemplo marcados como tal (`demo_returns.py`).
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.urls import reverse

from maud.modules.accounts.api import OperationsPanel, PanelPolicy
from maud.modules.products.api import product_status_labels
from maud.modules.providers.api import role_label
from maud.shared.formatting import EMPTY, day, number
from maud.web import demo_returns

STATUS_STYLE = {
    "ACTIVE": "on",
    "INACTIVE": "mid",
    "DRAFT": "soft",
    "EXPIRED": "off",
    "CLOSED": "off",
}
MONTHS = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
SHARE_STYLES = ("a", "b", "c", "d", "e")
LEGEND_MAX = 3  # legenda em até duas linhas: até 3 nomes; com mais, os 2 maiores e "outros"
PENDENCY_STYLES = ("w1", "w2", "w3", "w4", "w4", "w4")
EMPTY_SCOPE = "nada neste recorte"
PANEL_ROWS = 5
PENDENCY_SHORT = {  # o cartão já se chama Pendências: o nome diz só o que falta
    "policy_past_end_date": "vigência vencida",
    "policy_contract_missing": "contrato",
    "mandate_not_in_force": "regulamento",
    "insurer_fee_missing": "custo seguradora",
    "active_account_missing": "conta ativa",
    "account_in_draft": "conta em rascunho",
}
CHART_W, CHART_H, CHART_PAD = 600, 170, 14


def plural(count: int, one: str, many: str) -> str:
    return one if count == 1 else many


def pct(value: Decimal | None, places: int = 2, signed: bool = False) -> str:
    if value is None:
        return EMPTY
    text = f"{number(value, places)}%"
    return f"+{text}" if signed and value > 0 else text


def share(count: int | Decimal, total: int | Decimal) -> Decimal:
    """Parte do total, em %."""
    return Decimal(count) * 100 / Decimal(total) if total else Decimal(0)


# ---------- cartões de número ----------


def card(
    *,
    icon: str,
    title: str,
    value: int,
    caption: str,
    parts: list[tuple[str, int, str]],
    url: str,
    url_label: str,
    warn: bool = False,
) -> dict[str, Any]:
    """Todo cartão tem as mesmas quatro áreas, na mesma altura: topo (ícone, título, botão),
    número com a legenda curta, uma barra (o todo dividido nas partes) e a legenda
    "● nome número" (até duas linhas; com mais partes, as maiores e o resto em "outros").
    `parts` = (estilo, quantidade, nome), na ordem da barra."""
    total = sum(count for _, count, _ in parts)
    shown = [(style, count, label) for style, count, label in parts if count]
    legend = shown
    if len(shown) > LEGEND_MAX:
        biggest = sorted(shown, key=lambda part: -part[1])[: LEGEND_MAX - 1]
        legend = [*biggest, ("rest", total - sum(c for _, c, _ in biggest), "outros")]
    return {
        "icon": icon,
        "title": title,
        "value": value,
        "caption": caption,
        "bar": [
            {"style": style, "count": count, "label": label, "width": f"{share(count, total):.2f}"}
            for style, count, label in shown
        ],
        "legend": [
            {"style": style, "count": count, "label": label} for style, count, label in legend
        ],
        "url": url,
        "url_label": url_label,
        "warn": warn,
    }


def overview_cards(panel: OperationsPanel) -> list[dict[str, Any]]:
    labels = product_status_labels()
    products = []
    for code, label in labels.items():
        count = panel.products_by_status.get(code, 0)
        products.append(
            (STATUS_STYLE[code], count, label.lower() if count == 1 else f"{label.lower()}s")
        )
    total_products = sum(count for _, count, _ in products)
    blocked = panel.active_policies - panel.accepting
    accounts = panel.accounts_by_status
    active_accounts = accounts.get("ACTIVE", 0)
    inactive, closed = accounts.get("INACTIVE", 0), accounts.get("CLOSED", 0)
    below = "#atencao"
    return [
        card(
            icon="package",
            title="Produtos ativos",
            value=panel.products_by_status.get("ACTIVE", 0),
            caption=f"de {total_products}" if total_products else EMPTY_SCOPE,
            parts=products,
            url=reverse("products_list"),
            url_label="Abrir produtos",
        ),
        card(
            icon="shield-check",
            title="Apólices ativas",
            value=panel.active_policies,
            caption=f"{round(share(panel.accepting, panel.active_policies))}% aceitam"
            if panel.active_policies
            else EMPTY_SCOPE,
            parts=[
                ("ok", panel.accepting, plural(panel.accepting, "aceita", "aceitam")),
                ("err", blocked, plural(blocked, "bloqueada", "bloqueadas")),
            ],
            url=below,
            url_label="Ver as apólices",
        ),
        card(
            icon="building-bank",
            title="Contas ativas",
            value=active_accounts,
            caption=f"em {panel.active_custodians} "
            f"{plural(panel.active_custodians, 'custodiante', 'custodiantes')}"
            if panel.active_custodians
            else EMPTY_SCOPE,
            parts=[
                ("on", active_accounts, plural(active_accounts, "ativa", "ativas")),
                ("soft", accounts.get("DRAFT", 0), "rascunho"),
                ("mid", inactive, plural(inactive, "inativa", "inativas")),
                ("off", closed, plural(closed, "encerrada", "encerradas")),
            ],
            url=below,
            url_label="Ver as apólices",
        ),
        card(
            icon="alert-circle",
            title="Pendências",
            value=panel.pendencies,
            caption=f"em {panel.policies_with_pendencies} "
            f"{plural(panel.policies_with_pendencies, 'apólice', 'apólices')}"
            if panel.pendencies
            else ("tudo em dia" if panel.active_policies else EMPTY_SCOPE),
            parts=[
                (style, count, PENDENCY_SHORT.get(code, code))
                for (code, count), style in zip(
                    sorted(panel.pendencies_by_code.items(), key=lambda pair: -pair[1]),
                    PENDENCY_STYLES,
                    strict=False,
                )
            ],
            url=below,
            url_label="Ver as apólices com pendência",
            warn=bool(panel.pendencies),
        ),
    ]


# ---------- rentabilidade ----------


def last_closed_months(on: date, count: int = 12) -> list[str]:
    """Os `count` meses fechados antes de `on` (o mês corrente ainda não fechou)."""
    labels, year, month = [], on.year, on.month
    for _ in range(count):
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
        labels.append(f"{MONTHS[month - 1]}/{str(year)[2:]}")
    return labels[::-1]


def chart(portfolio: demo_returns.PortfolioReturns, months: list[str]) -> dict[str, Any]:
    """Uma barra por mês (retorno do mês, mediana das apólices) e a meta do mês tracejada.
    Barra abaixo de zero fica vermelha. Eixo com três marcas; dica por mês ao passar o mouse."""
    monthly, target = portfolio.monthly, portfolio.target_monthly
    values = [*monthly, *target, Decimal(0)]
    low, high = min(values), max(values)
    pad = (high - low) / 10 or Decimal("0.1")
    low, high = min(low - pad, Decimal(0)), high + pad
    span = high - low
    slot = Decimal(CHART_W) / len(months)
    bar = slot * Decimal("0.56")

    def y(value: Decimal) -> Decimal:
        return (high - value) / span * CHART_H

    zero = y(Decimal(0))
    bars = []
    for i, (month, value) in enumerate(zip(months, monthly, strict=True)):
        top, bottom = (y(value), zero) if value >= 0 else (zero, y(value))
        bars.append(
            {
                "x": f"{i * slot + (slot - bar) / 2:.1f}",
                "w": f"{bar:.1f}",
                "y": f"{top:.1f}",
                "h": f"{max(bottom - top, Decimal(1)):.1f}",
                "down": value < 0,
                "slot_x": f"{i * slot:.1f}",
                "slot_w": f"{slot:.1f}",
                "tip": f"{month}: carteira {pct(value, 2, signed=True)} · meta {pct(target[i], 2)}",
            }
        )
    target_points = " ".join(
        f"{i * slot + slot / 2:.1f},{y(value):.1f}" for i, value in enumerate(target)
    )
    ticks = [high - span * part / 2 for part in (0, 1, 2)]
    return {
        "w": CHART_W,
        "h": CHART_H,
        "bars": bars,
        "target": target_points,
        "zero": f"{zero:.1f}",
        "ticks": [{"y": f"{y(t):.1f}", "label": pct(t, 1)} for t in ticks],
        "labels": [m if (len(months) - 1 - i) % 2 == 0 else "" for i, m in enumerate(months)],
    }


@dataclass(frozen=True)
class Returns:
    context: dict[str, Any]
    by_policy: dict[Any, Decimal]


def returns(panel: OperationsPanel) -> Returns:
    if not settings.PANEL_DEMO_RETURNS or not panel.policies:
        return Returns(context={"available": False}, by_policy={})
    portfolio = demo_returns.portfolio({p.policy_id: p.target_spread_pct for p in panel.policies})
    assert portfolio is not None
    months = last_closed_months(panel.as_of)
    delta = (portfolio.last_month - portfolio.target_last_month).quantize(Decimal("0.01"))
    delta = delta if delta else Decimal(0)  # nada de "-0,00"
    return Returns(
        context={
            "available": True,
            "example": True,
            "month": months[-1],
            "last": pct(portfolio.last_month, 2, signed=True),
            "delta": f"{'+' if delta > 0 else ''}{number(delta, 2)} p.p.",
            "delta_style": "up" if delta > 0 else "down" if delta < 0 else "flat",
            "year": pct(portfolio.cumulative[-1], 1, signed=True),
            "year_target": pct(portfolio.target_cumulative[-1], 1),
            "above": portfolio.above_target,
            "policies": portfolio.policies,
            "above_width": f"{share(portfolio.above_target, portfolio.policies):.2f}",
            "chart": chart(portfolio, months),
        },
        by_policy={pid: s.last_month for pid, s in portfolio.by_policy.items()},
    )


def targets_summary(panel: OperationsPanel) -> str:
    """Uma linha: "meta SOFR + 1,50% a 4,00% a.a."."""
    parts = []
    for item in panel.targets:
        low, high = number(item.lowest_spread_pct, 2), number(item.highest_spread_pct, 2)
        spread = f"{low}%" if low == high else f"{low}% a {high}%"
        parts.append(f"{item.benchmark} + {spread} a.a.")
    return " · ".join(parts)


# ---------- tabela e lista completa ----------


def policy_row(policy: PanelPolicy, monthly: dict[Any, Decimal]) -> dict[str, Any]:
    month = monthly.get(policy.policy_id)
    return {
        "policy": policy,
        "until": day(policy.effective_until) if policy.effective_until else "sem fim",
        "cost": pct(policy.cost_rate_pct),
        "pendencies": len(policy.pendencies),
        "pendency_text": "\n".join(text.rstrip(".") for text in policy.pendencies),
        "return": pct(month, 2, signed=True) if month is not None else EMPTY,
        "return_down": month is not None and month < 0,
        "url": reverse("accounts_product", args=[policy.product_id]),
    }


def panel_context(panel: OperationsPanel) -> dict[str, Any]:
    result = returns(panel)
    total_rate = sum((share.rate_pct for share in panel.cost_by_role), Decimal(0))
    return {
        "panel": panel,
        "as_of": day(panel.as_of),
        "cards": overview_cards(panel),
        "returns": result.context,
        "targets": targets_summary(panel),
        "median_cost": pct(panel.median_cost_pct),
        "cost_range": f"{pct(panel.lowest_cost_pct)} a {pct(panel.highest_cost_pct)}"
        if panel.median_cost_pct is not None and panel.lowest_cost_pct != panel.highest_cost_pct
        else "",
        "shares": [
            {
                "label": role_label(item.role).lower(),
                "rate": pct(item.rate_pct),
                "width": f"{share(item.rate_pct, total_rate):.2f}",
                "style": style,
            }
            for item, style in zip(panel.cost_by_role, SHARE_STYLES, strict=False)
        ],
        "monthly_costs": [
            {
                "currency": line.currency,
                "minimums": number(line.minimums),
                "fixed": number(line.fixed) if line.fixed else "",
            }
            for line in panel.monthly_costs
        ],
        "rows": [policy_row(p, result.by_policy) for p in panel.policies[:PANEL_ROWS]],
        "filter": filter_bar(panel),
    }


def list_context(panel: OperationsPanel, search: str, page: int, size: int = 20) -> dict[str, Any]:
    """Página da janela "Com pendência": só as apólices com pendência, das mais urgentes às
    menos; busca por produto ou apólice."""
    term = search.strip().lower()
    found = [
        p
        for p in panel.policies
        if p.pendencies
        and (
            not term
            or term in p.policy_number.lower()
            or term in p.product_code.lower()
            or term in p.product_name.lower()
        )
    ]
    pages = max(1, (len(found) + size - 1) // size)
    page = min(max(1, page), pages)
    monthly = returns(panel).by_policy
    return {
        "rows": [policy_row(p, monthly) for p in found[(page - 1) * size : page * size]],
        "total": len(found),
        "page": page,
        "pages": pages,
        "search": search,
        "has_returns": bool(monthly),
    }


def filter_bar(panel: OperationsPanel) -> dict[str, Any]:
    chosen = panel.filters
    return {
        "currencies": panel.currencies,
        "insurers": panel.insurers,
        "custodians": panel.custodians,
        "situations": (
            ("accepting", "Aceitando operações"),
            ("blocked", "Bloqueadas"),
            ("pending", "Com pendência"),
        ),
        "currency": chosen.currency or "",
        "situation": chosen.situation or "",
        "insurer": str(chosen.insurer_entity_id or ""),
        "custodian": str(chosen.custodian_id or ""),
        "active": chosen.active,
    }
