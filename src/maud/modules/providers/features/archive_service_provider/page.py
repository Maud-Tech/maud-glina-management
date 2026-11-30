"""Ação da tela do prestador: arquivar. Exige `providers.change_serviceprovider`."""

from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from maud.modules.providers.features.archive_service_provider.handler import (
    ArchiveServiceProviderCommand,
    execute,
)
from maud.shared.errors import DomainError, NotFoundError
from maud.shared.screens import actor_id


@login_required
@permission_required("providers.change_serviceprovider", raise_exception=True)
@require_POST
def provider_archive(request: HttpRequest, provider_id: UUID) -> HttpResponse:
    try:
        provider = execute(
            ArchiveServiceProviderCommand(
                actor_id=actor_id(request),
                provider_id=provider_id,
                reason=request.POST.get("reason", ""),
            )
        )
    except NotFoundError:
        raise Http404 from None
    except DomainError as error:
        messages.error(request, error.message)
        return redirect(reverse("providers_edit", args=[provider_id]))
    messages.success(request, f"{provider.name} arquivado.")
    return redirect(reverse("providers_list"))
