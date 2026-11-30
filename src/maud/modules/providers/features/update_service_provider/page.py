"""Tela do prestador: ver e alterar papéis, BIC/SWIFT e observações.

Abrir exige `providers.view_serviceprovider`; gravar e arquivar, `providers.change_serviceprovider`.
Arquivado abre só para leitura.
"""

from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from maud.modules.providers.features.register_service_provider.page import (
    FIELD_BY_CODE,
    ProviderForm,
)
from maud.modules.providers.features.update_service_provider.handler import (
    UpdateServiceProviderCommand,
    execute,
)
from maud.modules.providers.models import ServiceProvider
from maud.modules.providers.queries import entity_names, get_provider
from maud.shared.errors import DomainError, NotFoundError
from maud.shared.screens import actor_id, add_domain_error, reason_field

TEMPLATE = "modules/providers/features/register_service_provider/page.html"
ROLE_LABELS = dict(ServiceProvider.Role.choices)


class EditProviderForm(ProviderForm):
    reason = reason_field()


@login_required
@permission_required("providers.view_serviceprovider", raise_exception=True)
def provider_edit(request: HttpRequest, provider_id: UUID) -> HttpResponse:
    try:
        provider = get_provider(provider_id)
    except NotFoundError:
        raise Http404 from None
    name = entity_names([provider.entity_id]).get(provider.entity_id, "")
    archived = provider.archived_at is not None
    can_save = request.user.has_perm("providers.change_serviceprovider")
    initial = {
        "roles": list(provider.roles),
        "swift_bic": provider.swift_bic,
        "notes": provider.notes,
    }
    form = EditProviderForm(request.POST if request.method == "POST" else None, initial=initial)
    if request.method == "POST":
        if not can_save:
            raise PermissionDenied
        if form.is_valid():
            data = form.cleaned_data
            try:
                execute(
                    UpdateServiceProviderCommand(
                        actor_id=actor_id(request),
                        provider_id=provider.id,
                        roles=tuple(data["roles"]),
                        swift_bic=data["swift_bic"],
                        notes=data["notes"],
                        reason=data["reason"],
                    )
                )
            except DomainError as error:
                add_domain_error(form, error, FIELD_BY_CODE)
            else:
                messages.success(request, f"{name} alterado.")
                return redirect(reverse("providers_edit", args=[provider.id]))
    title_start, _, title_last = name.rpartition(" ")
    return render(
        request,
        TEMPLATE,
        {
            "form": form,
            "provider": {"id": provider.id, "name": name},
            "editing": True,
            "archived": archived,
            "can_save": can_save,
            "can_archive": can_save and not archived,
            "role_labels": [ROLE_LABELS[code] for code in sorted(provider.roles)],
            "title_start": title_start,
            "title_last": title_last,
        },
        status=422 if form.errors else 200,
    )
