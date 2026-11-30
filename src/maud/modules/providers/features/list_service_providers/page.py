"""Tela da lista de prestadores: busca, papel, arquivados e paginação.

Exige `providers.view_serviceprovider`.
"""

from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from maud.modules.providers.features.list_service_providers.handler import (
    ListServiceProvidersQuery,
    execute,
)
from maud.modules.providers.models import ServiceProvider

TEMPLATE = "modules/providers/features/list_service_providers/page.html"
ROLE_LABELS = dict(ServiceProvider.Role.choices)


@login_required
@permission_required("providers.view_serviceprovider", raise_exception=True)
@require_GET
def provider_list(request: HttpRequest) -> HttpResponse:
    search = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    archived = request.GET.get("archived") == "1"
    items = execute(
        ListServiceProvidersQuery(
            role=role if role in ROLE_LABELS else None,
            search=search or None,
            include_archived=archived,
        )
    )
    page = Paginator(items, 25).get_page(request.GET.get("page"))
    rows = [{"item": item, "roles": [ROLE_LABELS[code] for code in item.roles]} for item in page]
    parameters = request.GET.copy()
    parameters.pop("page", None)
    return render(
        request,
        TEMPLATE,
        {
            "rows": rows,
            "page": page,
            "search": search,
            "role": role,
            "archived": archived,
            "roles": ROLE_LABELS.items(),
            "can_add": request.user.has_perm("providers.add_serviceprovider"),
            "page_query": urlencode(parameters),
        },
    )
