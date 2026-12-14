"""Consulta de preços de ativos e fronteira de importação XLSX."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from numbers import Real
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import Prefetch, Q
from django.http import FileResponse, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST
from openpyxl import load_workbook
from openpyxl.utils.datetime import from_excel

from maud.modules.assets.features.import_asset_prices.handler import (
    PriceImportError,
    PriceRow,
)
from maud.modules.assets.features.import_asset_prices.handler import execute as import_prices
from maud.modules.assets.models import AssetIdentifier, AssetPrice

TEMPLATE = "modules/assets/features/list_asset_prices/page.html"
HEADERS = ("tipo_identificador", "identificador", "data", "tipo_preco", "preco", "moeda")
MAX_FILE_SIZE = 5 * 1024 * 1024
MAX_ROWS = 10_000


def _date(raw: str) -> date | None:
    try:
        return date.fromisoformat(raw) if raw else None
    except ValueError:
        return None


def _parse_date(value: object, epoch: datetime) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, Real) and not isinstance(value, bool):
        numeric_value: Any = value
        parsed = from_excel(numeric_value, epoch=epoch)
        if isinstance(parsed, datetime):
            return parsed.date()
        if isinstance(parsed, date):
            return parsed
        raise ValueError("data numérica inválida")
    return date.fromisoformat(str(value).strip())


def _read_xlsx(content: bytes) -> tuple[PriceRow, ...]:
    workbook = load_workbook(BytesIO(content), read_only=True, data_only=False)
    sheet = workbook["Preços"] if "Preços" in workbook.sheetnames else workbook.active
    if sheet is None:
        workbook.close()
        raise PriceImportError(["O arquivo não possui uma planilha para importar."])
    rows = sheet.iter_rows(values_only=False)
    header_cells = next(rows, ())
    headers = tuple(str(cell.value or "").strip() for cell in header_cells)
    if headers != HEADERS:
        workbook.close()
        raise PriceImportError(["Cabeçalho inválido. Baixe o modelo e preserve as seis colunas."])
    parsed: list[PriceRow] = []
    errors: list[str] = []
    for row_number, cells in enumerate(rows, start=2):
        values = [cell.value for cell in cells[: len(HEADERS)]]
        if all(value in (None, "") for value in values):
            continue
        if len(parsed) >= MAX_ROWS:
            errors.append(f"O arquivo excede o limite de {MAX_ROWS} preços.")
            break
        if any(cell.data_type == "f" for cell in cells[: len(HEADERS)]):
            errors.append(f"Linha {row_number}: fórmulas não são permitidas.")
            continue
        try:
            if any(value in (None, "") for value in values):
                raise ValueError("todos os campos são obrigatórios")
            parsed.append(
                PriceRow(
                    row_number=row_number,
                    identifier_type=str(values[0]).strip().upper(),
                    identifier=str(values[1]).strip(),
                    price_date=_parse_date(values[2], workbook.epoch),
                    price_type=str(values[3]).strip().upper(),
                    price=Decimal(str(values[4]).strip()),
                    currency=str(values[5]).strip().upper(),
                )
            )
        except (InvalidOperation, ValueError, TypeError):
            errors.append(f"Linha {row_number}: valores ou formatos inválidos.")
    workbook.close()
    if not parsed and not errors:
        errors.append("O arquivo não possui preços para importar.")
    if errors:
        raise PriceImportError(errors)
    return tuple(parsed)


@login_required
@permission_required("assets.view_assetprice", raise_exception=True)
@require_GET
def price_list(request: HttpRequest) -> HttpResponse:
    search = request.GET.get("q", "").strip()
    price_type = request.GET.get("type", "")
    if price_type not in AssetPrice.Type.values:
        price_type = ""
    date_from = _date(request.GET.get("from", ""))
    date_to = _date(request.GET.get("to", ""))
    prices = AssetPrice.objects.select_related("asset", "currency").prefetch_related(
        Prefetch(
            "asset__identifiers",
            queryset=AssetIdentifier.objects.order_by("-is_primary", "identifier_type", "value"),
        )
    )
    if search:
        prices = prices.filter(
            Q(asset__name__icontains=search)
            | Q(asset__short_name__icontains=search)
            | Q(asset__identifiers__value__icontains=search)
        ).distinct()
    if price_type:
        prices = prices.filter(price_type=price_type)
    if date_from:
        prices = prices.filter(price_date__gte=date_from)
    if date_to:
        prices = prices.filter(price_date__lte=date_to)
    page = Paginator(prices.order_by("-price_date", "asset__name", "price_type"), 25).get_page(
        request.GET.get("page")
    )
    rows = []
    for item in page:
        identifiers = list(item.asset.identifiers.all())
        rows.append({"item": item, "identifier": identifiers[0] if identifiers else None})
    parameters = request.GET.copy()
    parameters.pop("page", None)
    return render(
        request,
        TEMPLATE,
        {
            "rows": rows,
            "page": page,
            "search": search,
            "price_type": price_type,
            "price_types": AssetPrice.Type.choices,
            "date_from": date_from,
            "date_to": date_to,
            "page_query": urlencode(parameters),
            "can_add": request.user.has_perm("assets.add_assetprice"),
            "can_change": request.user.has_perm("assets.change_assetprice"),
            "current_menu": "assets_prices_list",
        },
    )


@login_required
@permission_required("assets.add_assetprice", raise_exception=True)
@require_POST
def price_import(request: HttpRequest) -> HttpResponse:
    uploaded = request.FILES.get("file")
    if uploaded is None:
        messages.error(request, "Selecione um arquivo XLSX.")
        return redirect("assets_prices_list")
    if (uploaded.size or 0) > MAX_FILE_SIZE or not (uploaded.name or "").lower().endswith(".xlsx"):
        messages.error(request, "Envie um arquivo XLSX de até 5 MB.")
        return redirect("assets_prices_list")
    try:
        count = import_prices(_read_xlsx(uploaded.read()))
    except (PriceImportError, OSError, ValueError) as error:
        errors = (
            error.errors if isinstance(error, PriceImportError) else ["O XLSX não pôde ser lido."]
        )
        for message in errors[:20]:
            messages.error(request, message)
        if len(errors) > 20:
            messages.error(request, f"Há mais {len(errors) - 20} erro(s) no arquivo.")
    else:
        messages.success(request, f"{count} preço(s) importado(s).")
    return redirect("assets_prices_list")


@login_required
@permission_required("assets.add_assetprice", raise_exception=True)
@require_GET
def price_template(request: HttpRequest) -> FileResponse:
    path = (
        Path(settings.BASE_DIR) / "src/maud/modules/assets/files/asset-price-import-template.xlsx"
    )
    return FileResponse(
        path.open("rb"), as_attachment=True, filename="modelo-importacao-precos.xlsx"
    )
