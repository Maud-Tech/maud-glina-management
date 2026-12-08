"""Ponto de entrada HTTP do módulo onboarding (usado só por config/api.py)."""

from maud.modules.onboarding.features.set_up_product import endpoint as _set_up_product  # noqa: F401
from maud.modules.onboarding.router import router

__all__ = ["router"]
