from django.contrib import admin
from django.http import HttpRequest

from maud.modules.providers.models import ProviderChange, ServiceProvider


class ReadOnlyAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Consulta apenas: escrita passa pelas slices (validação + histórico na mesma transação)."""

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object | None = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: object | None = None) -> bool:
        return False


@admin.register(ServiceProvider)
class ServiceProviderAdmin(ReadOnlyAdmin):
    list_display = ("entity", "roles", "swift_bic", "archived_at")


@admin.register(ProviderChange)
class ProviderChangeAdmin(ReadOnlyAdmin):
    list_display = ("provider", "action", "changed_by", "changed_at")
