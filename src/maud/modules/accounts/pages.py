"""Telas do módulo accounts (ADR 0010): uma linha por tela ou ação; o config/urls.py inclui.

As rotas ficam embaixo do produto: a aba Contas é parte da tela do produto.
"""

from django.urls import path

from maud.modules.accounts.features.change_account_status.page import account_status
from maud.modules.accounts.features.create_fee_schedule.page import (
    account_fee_new,
    policy_fee_new,
)
from maud.modules.accounts.features.get_account.page import account_detail
from maud.modules.accounts.features.list_policy_accounts.page import accounts_product
from maud.modules.accounts.features.open_account.page import account_new
from maud.modules.accounts.features.update_account.page import account_edit

PRODUCT = "products/<uuid:product_id>/accounts/"
ACCOUNT = PRODUCT + "<uuid:account_id>/"

urlpatterns = [
    path(PRODUCT, accounts_product, name="accounts_product"),
    path(PRODUCT + "new/", account_new, name="accounts_new"),
    path(PRODUCT + "fees/new/", policy_fee_new, name="accounts_policy_fee_new"),
    path(ACCOUNT, account_detail, name="accounts_detail"),
    path(ACCOUNT + "edit/", account_edit, name="accounts_edit"),
    path(ACCOUNT + "status/", account_status, name="accounts_status"),
    path(ACCOUNT + "fees/new/", account_fee_new, name="accounts_fee_new"),
]
