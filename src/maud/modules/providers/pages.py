"""Telas do módulo providers (ADR 0010): uma linha por tela ou ação; o config/urls.py inclui."""

from django.urls import path

from maud.modules.providers.features.archive_service_provider.page import provider_archive
from maud.modules.providers.features.list_service_providers.page import provider_list
from maud.modules.providers.features.register_service_provider.page import provider_new
from maud.modules.providers.features.update_service_provider.page import provider_edit

urlpatterns = [
    path("providers/", provider_list, name="providers_list"),
    path("providers/new/", provider_new, name="providers_new"),
    path("providers/<uuid:provider_id>/", provider_edit, name="providers_edit"),
    path("providers/<uuid:provider_id>/archive/", provider_archive, name="providers_archive"),
]
