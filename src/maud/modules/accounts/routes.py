"""Ponto de entrada HTTP do módulo accounts (usado só por config/api.py).

Importar o endpoint de uma slice registra a rota dela no router do módulo.
Leitura: GET /policies e GET /policies/{id}. Escrita (ADR 0013): contas, custos e vínculos de
prestadores, pelas mesmas slices da tela.
"""

from maud.modules.accounts.features.change_account_status import (  # noqa: F401
    endpoint as _account_status,
)
from maud.modules.accounts.features.create_fee_schedule import endpoint as _fee  # noqa: F401
from maud.modules.accounts.features.link_service_provider import endpoint as _link  # noqa: F401
from maud.modules.accounts.features.list_policies import endpoint as _list_policies  # noqa: F401
from maud.modules.accounts.features.open_account import endpoint as _open  # noqa: F401
from maud.modules.accounts.features.replace_service_provider import (  # noqa: F401
    endpoint as _replace,
)
from maud.modules.accounts.features.unlink_service_provider import (  # noqa: F401
    endpoint as _unlink,
)
from maud.modules.accounts.features.update_account import endpoint as _update  # noqa: F401
from maud.modules.accounts.router import router

__all__ = ["router"]
