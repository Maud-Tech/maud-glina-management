from django.contrib import admin
from django.http import HttpRequest

from maud.modules.transactions.models import (
    CapitalMovementAccount,
    CapitalMovementInbox,
    PolicyProcessingState,
    TransactionLeg,
    TransactionTicket,
)


class ReadOnlyAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object | None = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: object | None = None) -> bool:
        return False


@admin.register(PolicyProcessingState)
class PolicyProcessingStateAdmin(ReadOnlyAdmin):
    list_display = ("policy", "processing_date", "status", "updated_at")


@admin.register(CapitalMovementAccount)
class CapitalMovementAccountAdmin(ReadOnlyAdmin):
    list_display = ("policy", "currency", "account", "updated_at")


@admin.register(CapitalMovementInbox)
class CapitalMovementInboxAdmin(ReadOnlyAdmin):
    list_display = ("operation_id", "product_code", "operation_type", "status", "ticket")
    list_filter = ("status", "operation_type", "currency")


@admin.register(TransactionTicket)
class TransactionTicketAdmin(ReadOnlyAdmin):
    list_display = ("policy", "transaction_type", "operation_date", "settlement_date", "updated_at")
    list_filter = ("transaction_type", "operation_date")


@admin.register(TransactionLeg)
class TransactionLegAdmin(ReadOnlyAdmin):
    list_display = ("ticket", "account", "asset", "quantity", "unit_price")
