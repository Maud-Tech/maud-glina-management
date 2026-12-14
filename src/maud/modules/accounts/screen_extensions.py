"""Pontos de extensão de tela registrados por módulos superiores."""

from collections.abc import Callable
from typing import Any
from uuid import UUID

from django.contrib.auth.models import AbstractBaseUser, AnonymousUser

PolicyAccountsPanel = Callable[[UUID, str, AbstractBaseUser | AnonymousUser], dict[str, Any]]
_policy_accounts_panels: list[PolicyAccountsPanel] = []


def register_policy_accounts_panel(provider: PolicyAccountsPanel) -> None:
    if provider not in _policy_accounts_panels:
        _policy_accounts_panels.append(provider)


def policy_accounts_panels(
    policy_id: UUID, currency: str, user: AbstractBaseUser | AnonymousUser
) -> tuple[dict[str, Any], ...]:
    return tuple(provider(policy_id, currency, user) for provider in _policy_accounts_panels)
