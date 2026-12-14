from maud.modules.transactions.features.change_processing_state import endpoint as _processing  # noqa: F401
from maud.modules.transactions.features.create_ticket import endpoint as _create  # noqa: F401
from maud.modules.transactions.features.get_ticket import endpoint as _get  # noqa: F401
from maud.modules.transactions.features.list_tickets import endpoint as _list  # noqa: F401
from maud.modules.transactions.features.receive_capital_movement import endpoint as _capital  # noqa: F401
from maud.modules.transactions.features.set_capital_movement_account import (
    endpoint as _capital_account,  # noqa: F401
)
from maud.modules.transactions.features.update_ticket import endpoint as _update  # noqa: F401
from maud.modules.transactions.router import router

__all__ = ["router"]
