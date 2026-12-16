"""Compara o teste da gestão com a mesma carteira no mcore e grava um Excel. Só lê (SELECT).

    ../.venv/bin/python compare.py --mcore-env ~/maud/mcore/.env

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
    return {"days": days, "positions": positions, "tickets": tickets}


def read_mcore(env_path: Path, start: date, end: date) -> dict[str, Rows]:
    args = {"wallet": MCORE_WALLET, "start": start, "end": end}
    with connect_mcore(env_path) as db:
        days = db.execute(
            """SELECT s.summary_date AS day, n.nav, s.total_quote_number AS shares,
                      s.current_quote_value AS quota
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

    def row(self, values: list[Any], formats: list[str | None], *, different: bool = False) -> None:
        for column, (value, number_format) in enumerate(zip(values, formats, strict=True), start=1):
            cell = self.ws.cell(self.line, column, value)
            cell.border = LINE
            if number_format:
                cell.number_format = number_format
            if column > 1:
                cell.alignment = Alignment(horizontal="right")
            if different:
                cell.fill = DIFFERENT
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
    events = [t for t in mcore["tickets"] if t["type"] == "EVENT" and t["day"] <= last]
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
    explained = ZERO
    for event in events:
        explained += event["amount"]
        shares = (event["amount"] / event["amount_paid"]).quantize(Decimal("1"))
        summary.row(
            [
                f"Dividendo/evento {event['asset']} (data-com {event['event_date']:%d/%m/%Y}, "
                f"pago em {event['day']:%d/%m/%Y}): {shares} x {event['amount_paid'].normalize()}",
                event["amount"],
                None,
                None,
            ],
            [None, EXACT, None, None],
        )
        cell = summary.ws.cell(summary.line - 1, 1)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        summary.ws.row_dimensions[summary.line - 1].height = 46
    unexplained = nav_difference - explained
    summary.row(["Diferença sem explicação", unexplained, None, None], [None, EXACT, None, None])
    summary.ws.cell(summary.line - 1, 1).font = Font(bold=True)
    summary.ws.cell(summary.line - 1, 2).font = Font(bold=True)
    if events:
        summary.text("O mcore aplica os eventos dos ativos no processamento; a gestão ainda não.")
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
    daily = Sheet(book, "Dia a dia", [13, 17, 17, 14, 16, 16, 12, 12, 13, 12, 12, 13, 12])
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
            "Situação",
        ],
        freeze=True,
    )
    different_days = []
    for day in days:
        left, right = ours.get(day, empty), theirs.get(day, empty)
        nav_gap = difference(left.get("nav"), right.get("nav"))
        day_gap = difference(left.get("day_return"), right.get("day_return"))
        total_gap = difference(left.get("total_return"), right.get("total_return"))
        if not left or not right:
            status = "só na gestão" if left else "só no mcore"
        elif abs(nav_gap) < CENT and abs(day_gap) < RETURN_TOLERANCE:
            status = "igual"
        else:
            status = "diferente"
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
                status,
            ],
            [DATE, EXACT, EXACT, EXACT, EXACT, EXACT, *[PERCENT] * 6, None],
            different=status != "igual",
        )
    daily.line += 1
    daily.text(
        "Igual = PL com diferença menor que 1 centavo e retorno do dia igual até a 6ª casa "
        "(o mcore corta a cota em 8 casas; a gestão guarda 12)."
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
    for key in sorted(set(capital) | set(by_key)):
        left, right = by_key.get(key, empty), capital.get(key, empty)
        amount_gap = difference(left.get("amount"), right.get("amount"))
        share_gap = difference(left.get("shares"), right.get("shares"))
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
        "nav_difference": nav_difference,
        "return_difference": return_difference,
        "explained": explained,
        "unexplained": unexplained,
        "ticket_gaps": ticket_gaps,
        "shareholder_ok": shareholder_ok,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Compara gestão e mcore e grava um Excel.")
    parser.add_argument("--mcore-env", type=Path, required=True, help="arquivo com DB_HOST etc.")
    parser.add_argument("--mcore-label", default=f"carteira {MCORE_WALLET}")
    parser.add_argument("--scenario", type=Path, default=HERE / "scenario.json")
    parser.add_argument("--output", type=Path, default=HERE / "output" / "gestao-x-mcore.xlsx")
    options = parser.parse_args()

    scenario = json.loads(options.scenario.read_text())
    product = scenario["product_code"]
    start, end = (date.fromisoformat(scenario[k]) for k in ("start_date", "end_date"))

    management = read_management(product, start, end)
    if not management["days"]:
        sys.exit("A gestão local não tem nenhum dia fechado no período. Rode a etapa 4 antes.")
    mcore = read_mcore(options.mcore_env, start, end)
    if not mcore["days"]:
        sys.exit(f"A carteira {MCORE_WALLET} não existe ou não foi processada no mcore (etapa 5).")
    operations, issued_shares = read_shareholder(product)

    book, result = build_workbook(management, mcore, operations, issued_shares, options.mcore_label)
    options.output.parent.mkdir(parents=True, exist_ok=True)
    book.save(options.output)

    different = ", ".join(f"{day:%d/%m}" for day in result["different_days"]) or "nenhum"
    print(f"Dias comparados: {result['days']} | dias diferentes: {different}")
    print(f"Diferença no PL final (mcore - gestão): {result['nav_difference']:,.4f}")
    print(f"  explicada por dividendos/eventos:      {result['explained']:,.4f}")
    print(f"  sem explicação:                        {result['unexplained']:,.4f}")
    print(f"Passivo x gestão: {'igual' if result['shareholder_ok'] else 'DIFERENTE'}")
    print(f"Excel: {options.output}")


if __name__ == "__main__":
    main()
