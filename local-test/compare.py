"""Compara o teste da gestão com a mesma carteira no mcore e grava um Excel. Só lê (SELECT).

    ../.venv/bin/python compare.py --mcore-env ~/maud/mcore/.env [--product 202611999902]

Sem `--product`, usa o produto do roteiro. A carteira do mcore é sempre a mesma; a taxa dela é a
que estiver cadastrada lá.

Lê o ambiente `glina-local-test` (gestão e passivo, pelas portas locais) e o banco do mcore
apontado por `--mcore-env` (variáveis DB_HOST, DB_PORT, DB_NAME, DB_USER e DB_PASSWORD). Todas as
conexões abrem em modo somente leitura. Nenhuma senha é impressa nem vai para o Excel.
"""

import argparse
import json
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve().parent
MCORE_WALLET = "TESTE_GLINA_NOV2026"
CASH = "CAIXA"
FIRST_QUOTA = Decimal("100")
ZERO = Decimal("0")
CENT = Decimal("0.01")
# O mcore corta a cota em 8 casas e a gestão guarda 12; abaixo disto é só esse corte.
RETURN_TOLERANCE = Decimal("0.000001")

TICKET_NAMES = {
    "CONTRIBUTION": "Aporte",
    "REDEMPTION": "Resgate",
    "BUY": "Compra",
    "SELL": "Venda",
    "EVENT": "Dividendo/evento",
}

Rows = list[dict[str, Any]]


# ------------------------------------------------------------------ leitura


def read_env(path: Path) -> dict[str, str]:
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return values


def connect(**params: Any) -> psycopg.Connection[dict[str, Any]]:
    return psycopg.connect(
        **params,
        connect_timeout=10,
        options="-c default_transaction_read_only=on -c statement_timeout=60000",
        row_factory=psycopg.rows.dict_row,
    )


def connect_local(env_name: str, port: int) -> psycopg.Connection[dict[str, Any]]:
    env = read_env(HERE / env_name)
    return connect(
        host="127.0.0.1",
        port=port,
        dbname=env["POSTGRES_DB"],
        user=env["POSTGRES_USER"],
        password=env["POSTGRES_PASSWORD"],
    )


def connect_mcore(env_path: Path) -> psycopg.Connection[dict[str, Any]]:
    env = read_env(env_path)
    return connect(
        host=env["DB_HOST"],
        port=env["DB_PORT"],
        dbname=env["DB_NAME"],
        user=env["DB_USER"],
        password=env["DB_PASSWORD"],
    )


def read_management(product_code: str, start: date, end: date) -> dict[str, Rows]:
    args = {"product": product_code, "start": start, "end": end}
    with connect_local("management.env", 15435) as db:
        days = db.execute(
            """SELECT c.closing_date AS day, c.net_asset_value AS nav,
                      c.share_quantity AS shares, c.unit_price AS quota
               FROM positions_dailyclosing c
               JOIN products_policy p ON p.id = c.policy_id
               JOIN products_product pr ON pr.id = p.product_id
               WHERE pr.code = %(product)s
                 AND c.closing_date BETWEEN %(start)s AND %(end)s
               ORDER BY c.closing_date""",
            args,
        ).fetchall()
        costs = db.execute(
            """SELECT a.reference_date AS day, e.display_name AS provider,
                      a.accrued_amount AS amount, a.annual_rate_pct AS rate
               FROM positions_dailycostaccrual a
               JOIN products_policy p ON p.id = a.policy_id
               JOIN products_product pr ON pr.id = p.product_id
               JOIN providers_serviceprovider sp ON sp.id = a.provider_id
               JOIN entities_entity e ON e.id = sp.entity_id
               WHERE pr.code = %(product)s
                 AND a.reference_date BETWEEN %(start)s AND %(end)s
               ORDER BY 1, 2""",
            args,
        ).fetchall()
        positions = db.execute(
            """SELECT cp.position_date AS day, coalesce(i.value, %(cash)s) AS asset,
                      sum(cp.quantity) AS quantity, max(cp.current_price) AS price,
                      max(cp.price_reference_date) AS price_date,
                      sum(cp.quantity * cp.current_price) AS value
               FROM positions_closedposition cp
               JOIN positions_dailyclosing c ON c.id = cp.closing_id
               JOIN products_policy p ON p.id = c.policy_id
               JOIN products_product pr ON pr.id = p.product_id
               LEFT JOIN assets_assetidentifier i
                 ON i.asset_id = cp.asset_id AND i.identifier_type = 'INTERNAL'
               WHERE pr.code = %(product)s
                 AND cp.position_date BETWEEN %(start)s AND %(end)s
               GROUP BY 1, 2 ORDER BY 1, 2""",
            {**args, "cash": CASH},
        ).fetchall()
        tickets = db.execute(
            """SELECT t.operation_date AS day, t.transaction_type AS type, i.value AS asset,
                      abs(l.quantity) AS quantity, l.unit_price AS price,
                      coalesce(l.financial_amount, abs(l.quantity)) AS amount,
                      t.policy_share_quantity AS shares
               FROM transactions_transactionticket t
               JOIN transactions_transactionleg l ON l.ticket_id = t.id
               JOIN products_policy p ON p.id = t.policy_id
               JOIN products_product pr ON pr.id = p.product_id
               LEFT JOIN assets_assetidentifier i
                 ON i.asset_id = l.asset_id AND i.identifier_type = 'INTERNAL'
               WHERE pr.code = %(product)s
                 AND t.operation_date BETWEEN %(start)s AND %(end)s
                 AND (i.value IS NOT NULL
                      OR t.transaction_type IN ('CONTRIBUTION', 'REDEMPTION'))
               ORDER BY 1, 2, 3""",
            args,
        ).fetchall()
        # Eventos: o direito entra no patrimônio no reconhecimento e vira caixa na liquidação.
        events = db.execute(
            """SELECT coalesce(s.effect_date, ev.effective_settlement_date, r.effect_date) AS day,
                      'EVENT' AS type, i.value AS asset, r.effect_date AS recognized,
                      ev.event_date, ev.gross_amount_per_unit AS amount_paid,
                      r.eligible_quantity AS quantity, NULL::numeric AS price, r.amount,
                      NULL::numeric AS shares
               FROM positions_asseteventeffect r
               JOIN positions_dailyclosing c ON c.id = r.closing_id
               JOIN products_policy p ON p.id = c.policy_id
               JOIN products_product pr ON pr.id = p.product_id
               JOIN assets_assetevent ev ON ev.id = r.event_id
               LEFT JOIN positions_asseteventeffect s
                 ON s.economic_id = r.economic_id AND s.account_id = r.account_id
                AND s.stage = 'SETTLEMENT'
               LEFT JOIN assets_assetidentifier i
                 ON i.asset_id = r.asset_id AND i.identifier_type = 'INTERNAL'
               WHERE pr.code = %(product)s AND r.stage = 'RECOGNITION'
                 AND r.effect_date BETWEEN %(start)s AND %(end)s
               ORDER BY 1, 3""",
            args,
        ).fetchall()
    return {"days": days, "positions": positions, "tickets": tickets + events, "costs": costs}


def read_mcore(env_path: Path, start: date, end: date) -> dict[str, Rows]:
    args = {"wallet": MCORE_WALLET, "start": start, "end": end}
    with connect_mcore(env_path) as db:
        days = db.execute(
            """SELECT s.summary_date AS day, n.nav, s.total_quote_number AS shares,
                      s.current_quote_value AS quota, n.daily_fee AS cost
               FROM wallet w
               JOIN wallet_summary s ON s.wallet_id = w.id
               JOIN nav n ON n.wallet_id = w.id AND n.date = s.summary_date
               WHERE w.name = %(wallet)s AND s.summary_date BETWEEN %(start)s AND %(end)s
               ORDER BY 1""",
            args,
        ).fetchall()
        positions = db.execute(
            """SELECT cp.position_date AS day,
                      CASE WHEN cp.asset IS NULL THEN %(cash)s
                           ELSE coalesce(f.ticker, cp.asset::text) END AS asset,
                      sum(cp.quantity) AS quantity, max(cp.current_price) AS price,
                      max(cp.price_reference_date) AS price_date,
                      sum(cp.quantity * cp.current_price) AS value
               FROM wallet w
               JOIN wallet_and_bank_account_relationship r ON r.wallet_id = w.id
               JOIN closed_position cp ON cp.bank_account_id = r.bank_account_id
               LEFT JOIN financial_instrument_generic f ON f.id = cp.asset
               WHERE w.name = %(wallet)s AND cp.position_date BETWEEN %(start)s AND %(end)s
               GROUP BY 1, 2 ORDER BY 1, 2""",
            {**args, "cash": CASH},
        ).fetchall()
        # Boleta gerada por evento conta na data em que paga. Fora a contrapartida de caixa que o
        # mcore cria sozinho para cada compra e venda (a gestão guarda como perna da boleta).
        tickets = db.execute(
            """SELECT CASE WHEN t.event_id IS NULL THEN t.date_op ELSE t.date_liq END AS day,
                      CASE WHEN t.event_id IS NULL THEN upper(t.transaction_type)
                           ELSE 'EVENT' END AS type,
                      coalesce(f.ticker, fe.ticker) AS asset,
                      t.quantity, t.price, t.financial_amount AS amount,
                      e.event_date, e.amount_paid
               FROM wallet w
               JOIN wallet_and_bank_account_relationship r ON r.wallet_id = w.id
               JOIN transaction_ticket t ON t.bank_account_id = r.bank_account_id
               LEFT JOIN financial_instrument_generic f ON f.id = t.object_id
               LEFT JOIN events e ON e.id = t.event_id
               LEFT JOIN financial_instrument_generic fe ON fe.id = e.object_id
               WHERE w.name = %(wallet)s AND t.date_op BETWEEN %(start)s AND %(end)s
                 AND (t.object_id IS NOT NULL OR t.event_id IS NOT NULL
                      OR t.transaction_type NOT IN ('buy', 'sell'))
               ORDER BY 1, 2, 3""",
            args,
        ).fetchall()
    # O dia em que o evento entra no patrimônio: o útil seguinte à data-com, ou ela mesma se paga
    # no próprio dia.
    for row in tickets:
        if row["type"] == "EVENT":
            later = [d["day"] for d in days if d["day"] > row["event_date"]]
            same_day = row["day"] == row["event_date"]
            row["recognized"] = row["day"] if same_day or not later else min(later)
    return {"days": days, "positions": positions, "tickets": tickets}


def read_shareholder(product_code: str) -> tuple[Rows, Decimal]:
    with connect_local("shareholder.env", 15434) as db:
        operations = db.execute(
            """SELECT o.settlement_date AS day,
                      CASE o.operation_type WHEN 0 THEN 'CONTRIBUTION'
                           ELSE 'REDEMPTION' END AS type,
                      o.paid_amount AS amount, p.quantity AS shares, p.unit_price AS quota
               FROM operations_operation o
               JOIN policies_policy po ON po.id = o.policy_id
               JOIN LATERAL (SELECT * FROM operations_operationpricing x
                             WHERE x.operation_id = o.id ORDER BY x.version DESC LIMIT 1) p ON true
               WHERE po.product_code = %s AND o.status = 'SETTLED' AND o.operation_type IN (0, 1)
               ORDER BY 1, 2""",
            (product_code,),
        ).fetchall()
        balance = db.execute(
            """SELECT b.issued_quantity AS shares FROM operations_policybalance b
               JOIN policies_policy po ON po.id = b.policy_id WHERE po.product_code = %s""",
            (product_code,),
        ).fetchone()
    return operations, balance["shares"] if balance else ZERO


# ------------------------------------------------------------------ contas


def with_returns(days: Rows) -> dict[date, dict[str, Any]]:
    """Retorno do dia (cota sobre a cota anterior) e acumulado (sobre a cota inicial 100)."""
    result = {}
    previous = FIRST_QUOTA
    for row in days:
        result[row["day"]] = {
            **row,
            "day_return": row["quota"] / previous - 1,
            "total_return": row["quota"] / FIRST_QUOTA - 1,
        }
        previous = row["quota"]
    return result


def running_total(rows: Rows, date_key: str, amount_key: str, days: list[date]) -> list[Decimal]:
    """Acumulado até cada dia."""
    return [sum((r[amount_key] for r in rows if r[date_key] <= day), ZERO) for day in days]


def result_by_asset(source: dict[str, Rows], last_day: date) -> dict[str, dict[str, Decimal]]:
    """Resultado do período por ativo: valor final + vendas - compras, e os eventos à parte."""
    result: dict[str, dict[str, Decimal]] = defaultdict(lambda: {"price": ZERO, "event": ZERO})
    for row in source["positions"]:
        if row["day"] == last_day and row["asset"] != CASH:
            result[row["asset"]]["price"] += row["value"]
    for row in source["tickets"]:
        if row["day"] > last_day:
            continue
        if row["type"] == "BUY":
            result[row["asset"]]["price"] -= row["amount"]
        elif row["type"] == "SELL":
            result[row["asset"]]["price"] += row["amount"]
        elif row["type"] == "EVENT":
            result[row["asset"]]["event"] += row["amount"]
    return result


# ------------------------------------------------------------------ planilha

MONEY = "#,##0.00"
EXACT = "#,##0.0000####"
PERCENT = "0.0000%"
DATE = "dd/mm/yyyy"
LINE = Border(bottom=Side(style="thin", color="D0D0D0"))
HEADER_LINE = Border(bottom=Side(style="medium", color="333333"))
DIFFERENT = PatternFill("solid", fgColor="FCE4D6")
EXPLAINED = PatternFill("solid", fgColor="FFF9E5")


class Sheet:
    def __init__(self, book: Workbook, title: str, widths: list[int]) -> None:
        self.ws = book.create_sheet(title)
        self.ws.sheet_view.showGridLines = False
        for index, width in enumerate(widths, start=1):
            self.ws.column_dimensions[get_column_letter(index)].width = width
        self.line = 1

    def text(self, value: str, *, bold: bool = False, size: int = 11) -> None:
        self.ws.cell(self.line, 1, value).font = Font(bold=bold, size=size)
        self.line += 1

    def header(self, names: list[str], *, freeze: bool = False) -> None:
        for column, name in enumerate(names, start=1):
            cell = self.ws.cell(self.line, column, name)
            cell.font = Font(bold=True)
            cell.alignment = Alignment(
                wrap_text=True, vertical="bottom", horizontal="left" if column == 1 else "right"
            )
            cell.border = HEADER_LINE
        self.ws.row_dimensions[self.line].height = 32
        self.line += 1
        if freeze:
            self.ws.freeze_panes = self.ws.cell(self.line, 2)

    def row(
        self,
        values: list[Any],
        formats: list[str | None],
        *,
        different: bool = False,
        explained: bool = False,
    ) -> None:
        for column, (value, number_format) in enumerate(zip(values, formats, strict=True), start=1):
            cell = self.ws.cell(self.line, column, value)
            cell.border = LINE
            if number_format:
                cell.number_format = number_format
            if column > 1:
                cell.alignment = Alignment(horizontal="right")
            if different:
                cell.fill = EXPLAINED if explained else DIFFERENT
        self.line += 1


def difference(left: Decimal | None, right: Decimal | None) -> Decimal:
    return (right or ZERO) - (left or ZERO)


def build_workbook(
    management: dict[str, Rows],
    mcore: dict[str, Rows],
    operations: Rows,
    issued_shares: Decimal,
    mcore_label: str,
) -> tuple[Workbook, dict[str, Any]]:
    ours = with_returns(management["days"])
    theirs = with_returns(mcore["days"])
    days = sorted(set(ours) | set(theirs))
    last = days[-1]
    empty: dict[str, Any] = {}
    events = {}
    for name, source in (("ours", management), ("theirs", mcore)):
        events[name] = [
            t for t in source["tickets"] if t["type"] == "EVENT" and t["recognized"] <= last
        ]
    event_totals = {k: running_total(v, "recognized", "amount", days) for k, v in events.items()}
    cost_totals = {
        "ours": running_total(management["costs"], "day", "amount", days),
        "theirs": running_total(mcore["days"], "day", "cost", days),
    }
    book = Workbook()
    if book.active is not None:
        book.remove(book.active)

    # -- Resumo
    summary = Sheet(book, "Resumo", [46, 20, 20, 20])
    summary.text("Teste gestão x mcore", bold=True, size=14)
    summary.text(f"Período: {days[0]:%d/%m/%Y} a {last:%d/%m/%Y} ({len(days)} dias úteis), em US$")
    summary.text("Gestão e passivo: ambiente de teste local")
    summary.text(f"mcore: {mcore_label}")
    summary.line += 1
    summary.header(["", "Gestão", "mcore", "Diferença (mcore - gestão)"])
    final_ours, final_theirs = ours.get(last, empty), theirs.get(last, empty)
    flows = {}
    for name, source in (("ours", management), ("theirs", mcore)):
        flows[name] = sum(
            (t["amount"] if t["type"] == "CONTRIBUTION" else -t["amount"])
            for t in source["tickets"]
            if t["type"] in ("CONTRIBUTION", "REDEMPTION")
        )
    nav_difference = difference(final_ours.get("nav"), final_theirs.get("nav"))
    return_difference = difference(final_ours.get("total_return"), final_theirs.get("total_return"))
    for label, left, right, number_format in (
        ("Patrimônio final", final_ours.get("nav"), final_theirs.get("nav"), EXACT),
        ("Aportes menos resgates", flows["ours"], flows["theirs"], MONEY),
        (
            "Resultado do período",
            (final_ours.get("nav") or ZERO) - flows["ours"],
            (final_theirs.get("nav") or ZERO) - flows["theirs"],
            EXACT,
        ),
        ("Quantidade de cotas", final_ours.get("shares"), final_theirs.get("shares"), EXACT),
        ("Cota final", final_ours.get("quota"), final_theirs.get("quota"), EXACT),
        (
            "Retorno do período",
            final_ours.get("total_return"),
            final_theirs.get("total_return"),
            PERCENT,
        ),
    ):
        summary.row(
            [label, left, right, difference(left, right)],
            [None, number_format, number_format, number_format],
        )
    summary.line += 1

    summary.text("De onde vem a diferença no patrimônio final", bold=True)
    summary.header(["", "US$", "", ""])
    summary.row(
        ["Diferença (mcore - gestão)", nav_difference, None, None], [None, EXACT, None, None]
    )
    event_gap = event_totals["theirs"][-1] - event_totals["ours"][-1]
    cost_gap = cost_totals["theirs"][-1] - cost_totals["ours"][-1]
    explained = event_gap - cost_gap
    for label, value in (
        ("Dividendos/eventos a mais no mcore", event_gap),
        ("Custo cobrado a mais no mcore (reduz o PL)", -cost_gap),
    ):
        summary.row([label, value, None, None], [None, EXACT, None, None])
    unexplained = nav_difference - explained
    summary.row(["Diferença sem explicação", unexplained, None, None], [None, EXACT, None, None])
    summary.ws.cell(summary.line - 1, 1).font = Font(bold=True)
    summary.ws.cell(summary.line - 1, 2).font = Font(bold=True)
    summary.line += 1

    summary.text("Custos e eventos no período (US$)", bold=True)
    summary.header(["", "Gestão", "mcore", "Diferença (mcore - gestão)"])
    for label, totals_by_side in (
        ("Dividendos/eventos", event_totals),
        ("Custo apropriado", cost_totals),
    ):
        left, right = totals_by_side["ours"][-1], totals_by_side["theirs"][-1]
        summary.row([label, left, right, right - left], [None, EXACT, EXACT, EXACT])
    charged = {
        "ours": len({c["day"] for c in management["costs"] if c["amount"]}),
        "theirs": len([d for d in mcore["days"] if d["cost"]]),
    }
    summary.row(
        [
            "Dias com custo",
            charged["ours"],
            charged["theirs"],
            charged["theirs"] - charged["ours"],
        ],
        [None, "0", "0", "0"],
    )
    if any(charged.values()):
        summary.text("Gestão: custo de cada dia sobre o PL do dia anterior; o primeiro não tem.")
        summary.text("mcore: custo de cada dia sobre o PL do próprio dia, desde o primeiro.")
    summary.line += 1

    summary.text("Resultado por ativo no período (US$)", bold=True)
    summary.header(["Ativo", "Gestão", "mcore", "Diferença (mcore - gestão)"])
    left_assets = result_by_asset(management, last)
    right_assets = result_by_asset(mcore, last)
    totals = [ZERO, ZERO]
    for asset in sorted(set(left_assets) | set(right_assets)):
        for kind, suffix in (("price", "preço"), ("event", "dividendo/evento")):
            left, right = left_assets[asset][kind], right_assets[asset][kind]
            if kind == "event" and not left and not right:
                continue
            totals[0] += left
            totals[1] += right
            summary.row(
                [f"{asset}: {suffix}", left, right, right - left],
                [None, EXACT, EXACT, EXACT],
                different=abs(right - left) >= CENT,
            )
    summary.row(["Total", *totals, totals[1] - totals[0]], [None, EXACT, EXACT, EXACT])
    for column in range(1, 5):
        summary.ws.cell(summary.line - 1, column).font = Font(bold=True)

    # -- Dia a dia
    daily = Sheet(
        book, "Dia a dia", [13, 17, 17, 14, 16, 16, 12, 12, 13, 12, 12, 13, 14, 14, 14, 13]
    )
    daily.header(
        [
            "Dia",
            "PL gestão",
            "PL mcore",
            "Diferença PL",
            "Cota gestão",
            "Cota mcore",
            "Retorno dia gestão",
            "Retorno dia mcore",
            "Diferença retorno dia",
            "Acumulado gestão",
            "Acumulado mcore",
            "Diferença acumulado",
            "PL: por eventos",
            "PL: por custo",
            "PL: sem explicação",
            "Situação",
        ],
        freeze=True,
    )
    different_days, unexplained_days = [], []
    for index, day in enumerate(days):
        left, right = ours.get(day, empty), theirs.get(day, empty)
        nav_gap = difference(left.get("nav"), right.get("nav"))
        day_gap = difference(left.get("day_return"), right.get("day_return"))
        total_gap = difference(left.get("total_return"), right.get("total_return"))
        by_events = event_totals["theirs"][index] - event_totals["ours"][index]
        by_costs = cost_totals["ours"][index] - cost_totals["theirs"][index]
        rest = nav_gap - by_events - by_costs
        if not left or not right:
            status = "só na gestão" if left else "só no mcore"
        elif abs(nav_gap) < CENT and abs(day_gap) < RETURN_TOLERANCE:
            status = "igual"
        elif abs(rest) < CENT:
            status = "explicada"
        else:
            status = "diferente"
        if status not in ("igual", "explicada"):
            unexplained_days.append(day)
        if status != "igual":
            different_days.append(day)
        daily.row(
            [
                day,
                left.get("nav"),
                right.get("nav"),
                nav_gap,
                left.get("quota"),
                right.get("quota"),
                left.get("day_return"),
                right.get("day_return"),
                day_gap,
                left.get("total_return"),
                right.get("total_return"),
                total_gap,
                by_events,
                by_costs,
                rest,
                status,
            ],
            [DATE, *[EXACT] * 5, *[PERCENT] * 6, *[EXACT] * 3, None],
            different=status != "igual",
            explained=status == "explicada",
        )
    daily.line += 1
    daily.text(
        "Igual = PL com diferença menor que 1 centavo e retorno do dia igual até a 6ª casa "
        "(o mcore corta a cota em 8 casas; a gestão guarda 12)."
    )
    daily.text(
        "Explicada = a diferença de PL acumulada até o dia é a soma das diferenças de eventos e de "
        "custo, com menos de 1 centavo de sobra."
    )

    # -- Custos
    providers = sorted({c["provider"] for c in management["costs"]})
    amounts = {(c["day"], c["provider"]): c["amount"] for c in management["costs"]}
    rates = {c["provider"]: c["rate"] for c in management["costs"]}
    sheet = Sheet(book, "Custos", [13, *[18] * len(providers), 18, 18, 18, 18, 18])
    sheet.header(
        [
            "Dia",
            *[f"{name} ({(rates[name] or ZERO).normalize():f}% a.a.)" for name in providers],
            "Total gestão",
            "mcore",
            "Acumulado gestão",
            "Acumulado mcore",
            "Diferença acumulada",
        ],
        freeze=True,
    )
    for index, day in enumerate(days):
        by_provider = [amounts.get((day, name), ZERO) for name in providers]
        left, right = cost_totals["ours"][index], cost_totals["theirs"][index]
        sheet.row(
            [
                day,
                *by_provider,
                sum(by_provider, ZERO),
                theirs.get(day, empty).get("cost"),
                left,
                right,
                right - left,
            ],
            [DATE, *[EXACT] * (len(providers) + 5)],
        )

    # -- Posições
    sheet = Sheet(book, "Posições", [13, 26, 17, 17, 16, 16, 14, 14, 18, 18, 15])
    sheet.header(
        [
            "Dia",
            "Ativo",
            "Quantidade gestão",
            "Quantidade mcore",
            "Preço gestão",
            "Preço mcore",
            "Data do preço gestão",
            "Data do preço mcore",
            "Valor gestão",
            "Valor mcore",
            "Diferença valor",
        ],
        freeze=True,
    )
    left_positions = {(p["day"], p["asset"]): p for p in management["positions"]}
    right_positions = {(p["day"], p["asset"]): p for p in mcore["positions"]}
    for key in sorted(set(left_positions) | set(right_positions)):
        left, right = left_positions.get(key, empty), right_positions.get(key, empty)
        gap = difference(left.get("value"), right.get("value"))
        cash = key[1] == CASH
        sheet.row(
            [
                *key,
                left.get("quantity"),
                right.get("quantity"),
                left.get("price"),
                right.get("price"),
                None if cash else left.get("price_date"),
                None if cash else right.get("price_date"),
                left.get("value"),
                right.get("value"),
                gap,
            ],
            [DATE, None, MONEY, MONEY, EXACT, EXACT, DATE, DATE, EXACT, EXACT, EXACT],
            different=abs(gap) >= CENT,
        )
    sheet.ws.auto_filter.ref = f"A1:K{sheet.line - 1}"

    # -- Boletas
    sheet = Sheet(book, "Boletas", [13, 20, 26, 17, 17, 16, 18, 18, 15])
    sheet.header(
        [
            "Dia",
            "Tipo",
            "Ativo",
            "Quantidade gestão",
            "Quantidade mcore",
            "Preço",
            "Financeiro gestão",
            "Financeiro mcore",
            "Diferença",
        ],
        freeze=True,
    )
    ticket_gaps = 0
    left_tickets = {(t["day"], t["type"], t["asset"] or ""): t for t in management["tickets"]}
    right_tickets = {(t["day"], t["type"], t["asset"] or ""): t for t in mcore["tickets"]}
    if len(left_tickets) != len(management["tickets"]) or len(right_tickets) != len(
        mcore["tickets"]
    ):
        raise SystemExit("Há duas boletas do mesmo dia, tipo e ativo; o script não separa.")
    for ticket_key in sorted(set(left_tickets) | set(right_tickets)):
        left, right = left_tickets.get(ticket_key, empty), right_tickets.get(ticket_key, empty)
        gap = difference(left.get("amount"), right.get("amount"))
        ticket_gaps += gap != 0
        traded = ticket_key[1] in ("BUY", "SELL")
        sheet.row(
            [
                ticket_key[0],
                TICKET_NAMES.get(ticket_key[1], ticket_key[1]),
                ticket_key[2] or None,
                left.get("quantity") if traded else None,
                right.get("quantity") if traded else None,
                (left or right).get("price") if traded else None,
                left.get("amount"),
                right.get("amount"),
                gap,
            ],
            [DATE, None, None, MONEY, MONEY, EXACT, MONEY, MONEY, MONEY],
            different=gap != 0,
        )

    # -- Passivo
    sheet = Sheet(book, "Passivo", [26, 14, 18, 18, 14, 18, 18, 14, 17])
    sheet.header(
        [
            "Dia",
            "Tipo",
            "Valor passivo",
            "Valor gestão",
            "Diferença valor",
            "Cotas passivo",
            "Cotas gestão",
            "Diferença cotas",
            "Cota usada no passivo",
        ],
        freeze=True,
    )
    capital = {
        (t["day"], t["type"]): t
        for t in management["tickets"]
        if t["type"] in ("CONTRIBUTION", "REDEMPTION")
    }
    by_key = {(o["day"], o["type"]): o for o in operations}
    shareholder_ok = True
    share_gaps, amount_gaps = [ZERO], [ZERO]
    for key in sorted(set(capital) | set(by_key)):
        left, right = by_key.get(key, empty), capital.get(key, empty)
        amount_gap = difference(left.get("amount"), right.get("amount"))
        share_gap = difference(left.get("shares"), right.get("shares"))
        share_gaps.append(abs(share_gap))
        amount_gaps.append(abs(amount_gap))
        different = bool(amount_gap or share_gap)
        shareholder_ok = shareholder_ok and not different
        sheet.row(
            [
                key[0],
                TICKET_NAMES[key[1]],
                left.get("amount"),
                right.get("amount"),
                amount_gap,
                left.get("shares"),
                right.get("shares"),
                share_gap,
                left.get("quota"),
            ],
            [DATE, None, MONEY, MONEY, MONEY, EXACT, EXACT, EXACT, EXACT],
            different=different,
        )
    share_gap = difference(issued_shares, final_ours.get("shares"))
    shareholder_ok = shareholder_ok and abs(share_gap) < Decimal("0.00000001")
    sheet.row(
        ["Total de cotas no fim", *[None] * 4, issued_shares, final_ours.get("shares"), share_gap],
        [*[None] * 5, EXACT, EXACT, EXACT],
    )
    return book, {
        "days": len(days),
        "different_days": different_days,
        "unexplained_days": unexplained_days,
        "event_gap": event_gap,
        "cost_gap": cost_gap,
        "final": (final_ours, final_theirs),
        "nav_difference": nav_difference,
        "return_difference": return_difference,
        "unexplained": unexplained,
        "ticket_gaps": ticket_gaps,
        "shareholder_ok": shareholder_ok,
        "share_gap": max(*share_gaps, abs(share_gap)),
        "amount_gap": max(amount_gaps),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Compara gestão e mcore e grava um Excel.")
    parser.add_argument("--mcore-env", type=Path, required=True, help="arquivo com DB_HOST etc.")
    parser.add_argument("--mcore-label", default=f"carteira {MCORE_WALLET}")
    parser.add_argument("--scenario", type=Path, default=HERE / "scenario.json")
    parser.add_argument("--product", help="código do produto; sem ele, o do roteiro")
    parser.add_argument("--output", type=Path, help="Excel de saída")
    options = parser.parse_args()

    scenario = json.loads(options.scenario.read_text())
    product = options.product or scenario["product_code"]
    output = options.output or HERE / "output" / f"gestao-x-mcore-{product}.xlsx"
    start, end = (date.fromisoformat(scenario[k]) for k in ("start_date", "end_date"))

    management = read_management(product, start, end)
    if not management["days"]:
        sys.exit("A gestão local não tem nenhum dia fechado no período. Rode a etapa 4 antes.")
    mcore = read_mcore(options.mcore_env, start, end)
    if not mcore["days"]:
        sys.exit(f"A carteira {MCORE_WALLET} não existe ou não foi processada no mcore (etapa 5).")
    operations, issued_shares = read_shareholder(product)

    book, result = build_workbook(management, mcore, operations, issued_shares, options.mcore_label)
    output.parent.mkdir(parents=True, exist_ok=True)
    book.save(output)

    def names(days: list[date]) -> str:
        return ", ".join(f"{day:%d/%m}" for day in days) or "nenhum"

    ours, theirs = result["final"]
    print(f"Produto {product} x {options.mcore_label}")
    print(f"Dias comparados: {result['days']}")
    print(f"  com alguma diferença:  {names(result['different_days'])}")
    print(f"  sem explicação:        {names(result['unexplained_days'])}")
    for label, side in (("gestão", ours), ("mcore", theirs)):
        if side:
            print(f"PL final {label}: {side['nav']:,.4f} | retorno {side['total_return']:.4%}")
    print(f"Diferença no PL final (mcore - gestão): {result['nav_difference']:,.4f}")
    print(f"  por dividendos/eventos:                {result['event_gap']:,.4f}")
    print(f"  por custo:                             {-result['cost_gap']:,.4f}")
    print(f"  sem explicação:                        {result['unexplained']:,.4f}")
    print(f"Passivo x gestão: {'igual' if result['shareholder_ok'] else 'DIFERENTE'}")
    if not result["shareholder_ok"]:
        print(f"  maior diferença em valor: {result['amount_gap']:,.2f}")
        print(f"  maior diferença em cotas: {result['share_gap']:.12f}")
    print(f"Excel: {output}")


if __name__ == "__main__":
    main()
