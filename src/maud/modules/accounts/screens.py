"""Apoio comum às telas do módulo: o produto (cabeçalho e abas) e a conta dele, ou 404.

A aba Contas mora aqui e não no products (o products não importa o accounts): este módulo
monta o mesmo cabeçalho e as mesmas abas do produto, com Contas marcada.
"""

from typing import Any
from uuid import UUID

from django.contrib.auth.models import AbstractBaseUser, AnonymousUser
from django.http import Http404
from django.urls import reverse

from maud.modules.accounts.models import PolicyAccount
from maud.modules.accounts.queries import get_account
from maud.modules.products.api import ProductView, product_view
from maud.shared.errors import NotFoundError

PRODUCT_STATUS = {
    "DRAFT": ("draft", "Rascunho"),
    "ACTIVE": ("active", "Ativo"),
    "INACTIVE": ("inactive", "Inativo"),
    "EXPIRED": ("expired", "Expirado"),
    "CLOSED": ("closed", "Encerrado"),
}
PRODUCT_TABS = (
    ("overview", "Visão geral"),
    ("mandate", "Regulamento"),
    ("policy", "Apólice"),
    ("accounts", "Contas"),
    ("documents", "Documentos"),
    ("history", "Histórico"),
)


def product_or_404(product_id: UUID) -> ProductView:
    product = product_view(product_id)
    if product is None:
        raise Http404
    return product


def account_or_404(product: ProductView, account_id: UUID) -> PolicyAccount:
    try:
        account = get_account(account_id)
    except NotFoundError:
        raise Http404 from None
    if product.policy_id is None or account.policy_id != product.policy_id:
        raise Http404
    return account


def product_head(product: ProductView, user: AbstractBaseUser | AnonymousUser) -> dict[str, Any]:
    """O cabeçalho do produto com as abas; Contas aponta para a página deste módulo."""
    detail = reverse("products_detail", args=[product.id])
    tabs = [
        {
            "label": label,
            "url": reverse("accounts_product", args=[product.id])
            if key == "accounts"
            else f"{detail}?tab={key}",
            "on": key == "accounts",
        }
        for key, label in PRODUCT_TABS
    ]
    style, label = PRODUCT_STATUS.get(product.status, ("", product.status))
    title_start, _, title_last = product.name.rpartition(" ")
    return {
        "product": product,
        "product_tabs": tabs,
        "product_status_style": style,
        "product_status_label": label,
        "title_start": title_start,
        "title_last": title_last,
    }
