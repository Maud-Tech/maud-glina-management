"""Tela de prestador novo. Exige `providers.add_serviceprovider`.

A empresa vem das pessoas jurídicas do cadastro de entidades que ainda não são prestador.
`?role=` já marca um papel e `?next=` (endereço do próprio app) é para onde volta depois de salvar
(ex.: a aba Prestadores e custos, ao definir a estruturadora).
O formulário daqui também serve à edição (`update_service_provider/page.py`).
"""

from typing import Any
from uuid import UUID

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from maud.modules.entities.api import reference_queryset
from maud.modules.providers.features.register_service_provider.handler import (
    RegisterServiceProviderCommand,
    execute,
)
from maud.modules.providers.models import ServiceProvider
from maud.modules.providers.queries import COMPANY_KIND
from maud.shared.errors import DomainError
from maud.shared.screens import (
    actor_id,
    add_domain_error,
    area_input,
    select_input,
    set_choices,
    text_input,
)

TEMPLATE = "modules/providers/features/register_service_provider/page.html"
FIELD_BY_CODE = {
    "provider_roles_required": "roles",
    "provider_role_unknown": "roles",
    "provider_bic_invalid": "swift_bic",
    "provider_entity_not_found": "entity_id",
    "provider_must_be_company": "entity_id",
    "provider_already_registered": "entity_id",
    "provider_structurer_taken": "roles",
}


class ProviderForm(forms.Form):
    roles = forms.MultipleChoiceField(choices=ServiceProvider.Role.choices, required=False)
    swift_bic = forms.CharField(
        max_length=20, required=False, widget=text_input(autocomplete="off")
    )
    notes = forms.CharField(required=False, widget=area_input())


class NewProviderForm(ProviderForm):
    entity_id = forms.TypedChoiceField(coerce=UUID, widget=select_input())

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        taken = ServiceProvider.objects.values_list("entity_id", flat=True)
        companies = (
            reference_queryset("entity")
            .filter(entity_kind=COMPANY_KIND, archived_at__isnull=True)
            .exclude(pk__in=taken)
            .order_by("display_name")
            .values_list("id", "display_name")
        )
        set_choices(
            self,
            "entity_id",
            [("", "Escolha a empresa"), *((str(pk), name) for pk, name in companies)],
        )


@login_required
@permission_required("providers.add_serviceprovider", raise_exception=True)
def provider_new(request: HttpRequest) -> HttpResponse:
    back = request.GET.get("next", "")
    if not url_has_allowed_host_and_scheme(back, {request.get_host()}, request.is_secure()):
        back = reverse("providers_list")
    role = request.GET.get("role", "")
    initial = {"roles": [role]} if role in ServiceProvider.Role.values else None
    form = NewProviderForm(request.POST if request.method == "POST" else None, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            provider = execute(
                RegisterServiceProviderCommand(
                    actor_id=actor_id(request),
                    entity_id=data["entity_id"],
                    roles=tuple(data["roles"]),
                    swift_bic=data["swift_bic"],
                    notes=data["notes"],
                )
            )
        except DomainError as error:
            add_domain_error(form, error, FIELD_BY_CODE)
        else:
            messages.success(request, f"{provider.name} cadastrado como prestador.")
            return redirect(back)
    return render(
        request,
        TEMPLATE,
        {"form": form, "provider": None, "editing": False, "can_save": True, "back_url": back},
        status=422 if form.errors else 200,
    )
