"""Fachada pública do módulo accounts: a ÚNICA coisa que outros módulos podem importar daqui.

Funções recebem e devolvem tipos simples (nunca models do ORM).
Mudar uma assinatura deste arquivo é mudança de contrato entre frentes: combine antes.
"""

from uuid import UUID

from maud.modules.accounts.features.get_operations_panel.handler import (
    SITUATIONS,
    CostShare,
    MonthlyCost,
    OperationsPanel,
    Option,
    PanelFilters,
    PanelPolicy,
    TargetRange,
)
from maud.modules.accounts.features.get_operations_panel.handler import (
    execute as _operations_panel,
)
from maud.modules.accounts.models import PolicyAccount

__all__ = [
    "SITUATIONS",
    "CostShare",
    "MonthlyCost",
    "OperationsPanel",
    "Option",
    "PanelFilters",
    "PanelPolicy",
    "TargetRange",
    "operations_panel",
    "policy_account_ids",
]


def operations_panel(filters: PanelFilters | None = None) -> OperationsPanel:
    """Números do painel operacional (usado pela casca `web`), com filtros opcionais. Só lê."""
    return _operations_panel(filters)


def policy_account_ids(policy_id: UUID) -> tuple[UUID, ...]:
    """IDs das contas da apólice, sem expor models do ORM."""
    return tuple(PolicyAccount.objects.filter(policy_id=policy_id).values_list("id", flat=True))
