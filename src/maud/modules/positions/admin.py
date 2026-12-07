from django.contrib import admin
from django.http import HttpRequest

from maud.modules.positions.models import ClosedPosition


@admin.register(ClosedPosition)
class ClosedPositionAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Somente leitura; o processamento diário será o único escritor."""

    list_display = (
        "position_date",
        "account",
        "asset",
        "quantity",
        "current_price",
        "price_type",
    )
    list_filter = ("position_date", "price_type")
    search_fields = ("account__external_id", "asset__name", "asset__short_name")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(
        self, request: HttpRequest, obj: ClosedPosition | None = None
    ) -> bool:
        return False

    def has_delete_permission(
        self, request: HttpRequest, obj: ClosedPosition | None = None
    ) -> bool:
        return False
