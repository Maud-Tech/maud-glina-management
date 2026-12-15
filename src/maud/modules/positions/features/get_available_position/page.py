"""Resposta JSON para a conferência de saldo na boleta de venda."""

from uuid import UUID

from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_GET

from maud.modules.positions.features.get_available_position.handler import (
    AvailablePositionQuery,
    execute,
)
from maud.shared.errors import DomainError


@login_required
@permission_required("transactions.view_transactionticket", raise_exception=True)
@require_GET
def available_position(request: HttpRequest, policy_id: UUID) -> JsonResponse:
    try:
        account_id = UUID(request.GET.get("account", ""))
        asset_id = UUID(request.GET.get("asset", ""))
    except ValueError:
        return JsonResponse(
            {"code": "invalid_filter", "message": "Informe conta e ativo."}, status=422
        )
    try:
        result = execute(AvailablePositionQuery(policy_id, account_id, asset_id))
    except DomainError as error:
        return JsonResponse({"code": error.code, "message": error.message}, status=422)
    return JsonResponse(
        {
            "quantity": str(result.quantity),
            "position_date": result.position_date.isoformat() if result.position_date else None,
        }
    )
