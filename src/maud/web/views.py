"""Telas da casca: entrar, sair e o painel."""

from uuid import UUID

from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.views import LoginView
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from maud.modules.accounts.api import SITUATIONS, PanelFilters, operations_panel
from maud.web.panel import list_context, panel_context


class ShellLoginView(LoginView):
    template_name = "web/login.html"
    redirect_authenticated_user = True


def uuid_or_none(raw: str | None) -> UUID | None:
    try:
        return UUID(raw) if raw else None
    except ValueError:
        return None


def panel_filters(request: HttpRequest) -> PanelFilters:
    """Filtros do painel pela URL (dá para mandar o link); valor estranho é ignorado."""
    situation = request.GET.get("situation") or None
    return PanelFilters(
        currency=(request.GET.get("currency") or "").strip().upper()[:3] or None,
        situation=situation if situation in SITUATIONS else None,
        insurer_entity_id=uuid_or_none(request.GET.get("insurer")),
        custodian_id=uuid_or_none(request.GET.get("custodian")),
    )


@login_required
def dashboard(request: HttpRequest) -> HttpResponse:
    """Painel operacional para quem vê produtos (e já tem produto); senão, primeiros passos."""
    context = {}
    if request.user.has_perm("products.view_product"):
        filters = panel_filters(request)
        panel = operations_panel(filters)
        if panel.products_by_status or filters.active:
            context = panel_context(panel)
    return render(request, "web/dashboard.html", context)


@login_required
@permission_required("products.view_product", raise_exception=True)
def dashboard_policies(request: HttpRequest) -> HttpResponse:
    """Apólices com pendência (janela do painel), paginadas; volta só o pedaço de HTML que o htmx
    põe dentro da janela. Segue os mesmos filtros do painel."""
    try:
        page = int(request.GET.get("page", "1"))
    except ValueError:
        page = 1
    panel = operations_panel(panel_filters(request))
    context = list_context(panel, request.GET.get("q", ""), page)
    context["query"] = request.GET.copy()
    return render(request, "web/_panel_policies.html", context)
