from django.contrib import admin
from django.http import HttpRequest

from maud.modules.positions.models import (
    ClosedObligation,
    ClosedPosition,
    CostPayable,
    DailyClosing,
    DailyCostAccrual,
    ProcessingRun,
)


class ReadOnlyAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object | None = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: object | None = None) -> bool:
        return False


@admin.register(ProcessingRun)
class ProcessingRunAdmin(ReadOnlyAdmin):
    list_display = ("policy", "mode", "start_date", "target_date", "status", "failed_date")
    list_filter = ("mode", "status")


@admin.register(DailyClosing)
class DailyClosingAdmin(ReadOnlyAdmin):
    list_display = ("policy", "closing_date", "status", "net_asset_value", "unit_price")
    list_filter = ("status", "closing_date")


@admin.register(ClosedObligation)
class ClosedObligationAdmin(ReadOnlyAdmin):
    list_display = ("closing", "ticket", "account", "currency", "amount")


@admin.register(ClosedPosition)
class ClosedPositionAdmin(ReadOnlyAdmin):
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


@admin.register(DailyCostAccrual)
class DailyCostAccrualAdmin(ReadOnlyAdmin):
    list_display = ("policy", "reference_date", "provider", "currency", "accrued_amount")
    list_filter = ("reference_date", "currency")


@admin.register(CostPayable)
class CostPayableAdmin(ReadOnlyAdmin):
    list_display = ("policy", "provider", "competence_start", "amount", "paid_amount")
    list_filter = ("currency", "competence_start")
