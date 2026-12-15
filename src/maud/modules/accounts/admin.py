from django.contrib import admin
from django.http import HttpRequest

from maud.modules.accounts.models import (
    AccountChange,
    CostPaymentAccount,
    FeeSchedule,
    PolicyAccount,
)


class ReadOnlyAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Consulta apenas: escrita passa pelas slices (validação + histórico na mesma transação)."""

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object | None = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: object | None = None) -> bool:
        return False


@admin.register(PolicyAccount)
class PolicyAccountAdmin(ReadOnlyAdmin):
    list_display = ("external_id", "policy", "custodian", "broker", "currency", "status")
    list_filter = ("status", "account_type")


@admin.register(FeeSchedule)
class FeeScheduleAdmin(ReadOnlyAdmin):
    list_display = ("version", "policy", "account", "provider", "effective_from")


@admin.register(CostPaymentAccount)
class CostPaymentAccountAdmin(ReadOnlyAdmin):
    list_display = ("policy", "currency", "account", "updated_at")


@admin.register(AccountChange)
class AccountChangeAdmin(ReadOnlyAdmin):
    list_display = ("policy", "object_type", "action", "changed_by", "changed_at")
