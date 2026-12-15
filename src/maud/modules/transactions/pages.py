"""Rotas das telas operacionais de boletas."""

from django.urls import path

from maud.modules.transactions.features.change_processing_state.page import processing_state
from maud.modules.transactions.features.create_ticket.page import ticket_new
from maud.modules.transactions.features.list_tickets.page import asset_search, ticket_list
from maud.modules.transactions.features.set_capital_movement_account.page import (
    capital_movement_account,
)
from maud.modules.transactions.features.update_ticket.page import ticket_detail

urlpatterns = [
    path("transactions/assets/search/", asset_search, name="transactions_asset_search"),
    path("transactions/", ticket_list, name="transactions_list"),
    path("transactions/new/", ticket_new, name="transactions_new"),
    path(
        "transactions/policies/<uuid:policy_id>/tickets/<uuid:ticket_id>/",
        ticket_detail,
        name="transactions_detail",
    ),
    path(
        "transactions/policies/<uuid:policy_id>/processing-state/",
        processing_state,
        name="transactions_processing_state",
    ),
    path(
        "transactions/policies/<uuid:policy_id>/capital-movement-account/",
        capital_movement_account,
        name="transactions_capital_movement_account",
    ),
]
