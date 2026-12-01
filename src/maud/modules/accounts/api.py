"""Fachada pública do módulo accounts: a ÚNICA coisa que outros módulos podem importar daqui.

Funções recebem e devolvem tipos simples (nunca models do ORM).
Mudar uma assinatura deste arquivo é mudança de contrato entre frentes: combine antes.
"""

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
]


def operations_panel(filters: PanelFilters | None = None) -> OperationsPanel:
    """Números do painel operacional (usado pela casca `web`), com filtros opcionais. Só lê."""
    return _operations_panel(filters)
