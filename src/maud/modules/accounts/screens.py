"""Apoio comum às telas do módulo: o produto (cabeçalho e abas), a conta dele (ou 404) e o
bloco de prestadores e custos.

A aba Contas mora aqui e não no products (o products não importa o accounts): este módulo
monta o mesmo cabeçalho e as mesmas abas do produto, com Contas marcada.
"""

from typing import Any
from uuid import UUID

from django.contrib.auth.models import AbstractBaseUser, AnonymousUser
from django.http import Http404, HttpRequest
from django.urls import reverse

from maud.modules.accounts.display import fee_details, fee_summary
from maud.modules.accounts.features.list_fee_schedules.handler import (
    FeeScheduleItem,
    ListFeeSchedulesQuery,
)
from maud.modules.accounts.features.list_fee_schedules.handler import execute as list_fees
from maud.modules.accounts.features.list_service_providers.handler import (
    ListServiceProvidersQuery,
)
from maud.modules.accounts.features.list_service_providers.handler import (
    execute as list_providers,
)
from maud.modules.accounts.models import PolicyAccount
from maud.modules.accounts.queries import get_account
from maud.modules.products.api import ProductView, product_view
from maud.modules.providers.api import INSURER, ROLES, provider_choices, role_label
from maud.shared.clock import get_clock
from maud.shared.errors import NotFoundError
from maud.shared.formatting import day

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
    ("providers", "Prestadores e custos"),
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


OWN_TABS = {"providers": "accounts_providers", "accounts": "accounts_product"}


def product_head(
    product: ProductView, user: AbstractBaseUser | AnonymousUser, on: str = "accounts"
) -> dict[str, Any]:
    """O cabeçalho do produto com as abas; Prestadores e custos e Contas apontam para as páginas
    deste módulo."""
    detail = reverse("products_detail", args=[product.id])
    tabs = [
        {
            "label": label,
            "url": reverse(OWN_TABS[key], args=[product.id])
            if key in OWN_TABS
            else f"{detail}?tab={key}",
            "on": key == on,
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


def version_rows(items: list[FeeScheduleItem]) -> list[dict[str, Any]]:
    """Versões do custo com o que cada uma é hoje: em vigor, próxima ou substituída."""
    today = get_clock().now().date()
    rows = []
    for item in items:
        fee = item.fee
        if item.in_force:
            when, style = f"Em vigor desde {day(fee.effective_from)}", "active"
        elif fee.effective_from > today:
            when, style = f"Vale a partir de {day(fee.effective_from)}", "draft"
        else:
            when, style = f"Substituída · valeu a partir de {day(fee.effective_from)}", "closed"
        rows.append(
            {
                "fee": fee,
                "when": when,
                "style": style,
                "summary": fee_summary(fee),
                "details": fee_details(fee),
                "author": day(fee.created_at),
            }
        )
    return rows


def provider_section(
    product: ProductView,
    request: HttpRequest,
    *,
    policy_id: UUID | None = None,
    account: PolicyAccount | None = None,
) -> dict[str, Any]:
    """Bloco "Prestadores e custos" da apólice ou da conta: cada prestador, o custo dele em vigor,
    as versões e as ações (custo novo, desvincular, vincular outro)."""
    owner = {
        "policy_id": None if account else policy_id,
        "account_id": account.id if account else None,
    }
    items = list_providers(ListServiceProvidersQuery(**owner))
    open_owner = account is None or account.status != "CLOSED"
    if account is not None:
        fee_url = reverse("accounts_fee_new", args=[product.id, account.id])
        link_url = ""  # a conta não recebe vínculo
    else:
        fee_url = reverse("accounts_policy_fee_new", args=[product.id])
        link_url = reverse("accounts_policy_link", args=[product.id])
    rows = []
    for item in items:
        versions = (
            version_rows(list_fees(ListFeeSchedulesQuery(**owner, provider_id=item.provider_id)))
            if item.provider_id
            else []
        )
        fee = item.fee_in_force
        rows.append(
            {
                "item": item,
                "versions": versions,
                "fee_summary": fee_summary(fee) if fee else "",
                "fee_details": fee_details(fee) if fee else "",
                "fee_url": f"{fee_url}?provider={item.provider_id}"
                if item.provider_id
                else fee_url,
                "unlink_url": reverse("accounts_unlink", args=[product.id, item.link_id])
                if item.link_id
                else "",
            }
        )
    # Para vincular: prestadores ativos agrupados por papel, menos quem já está ali nesse papel.
    # Seguradora não entra: vem da apólice.
    taken = {(str(item.provider_id), item.role) for item in items}
    link_groups = []
    for role in ROLES:
        if role == INSURER:
            continue
        options = [
            (f"{pid}:{role}", name)
            for pid, name in provider_choices(role)
            if (pid, role) not in taken
        ]
        if options:
            link_groups.append({"label": role_label(role), "options": options})
    return {
        "providers": rows,
        "link_groups": link_groups,
        "link_url": link_url,
        # A conta não recebe vínculo (ADR 0014): custodiante e corretora são campos da conta.
        "can_link": request.user.has_perm("accounts.add_policyprovider")
        and open_owner
        and account is None,
        "can_unlink": request.user.has_perm("accounts.change_policyprovider") and open_owner,
        "can_fee": request.user.has_perm("accounts.add_feeschedule") and open_owner,
        "today": get_clock().now().date(),
    }
