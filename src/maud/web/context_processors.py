"""O que toda tela recebe: a identidade da gestora, o tema escolhido, o menu e a versão dos
arquivos da casca (CSS e JS)."""

from dataclasses import dataclass
from pathlib import Path

from django.contrib.staticfiles import finders
from django.http import HttpRequest

from maud.modules.branding.api import BrandingView, current_branding
from maud.shared.presentation import decimal_places
from maud.web.navigation import VisibleGroup, menu_for

THEME_COOKIE = "theme"
THEMES = ("dark", "light")
VERSIONED_ASSETS = ("web/app.css", "web/app.js")


def asset_version() -> str:
    """Muda quando o app.css ou o app.js mudam: vai no endereço deles (`?v=`) para o navegador
    não usar a cópia velha do cache depois de uma atualização."""
    stamps = []
    for name in VERSIONED_ASSETS:
        found = finders.find(name)
        if isinstance(found, str):
            stamps.append(Path(found).stat().st_mtime_ns)
    return format(max(stamps), "x") if stamps else "0"


@dataclass(frozen=True)
class Shell:
    branding: BrandingView
    theme: str
    menu: tuple[VisibleGroup, ...]
    asset_version: str
    decimal_places: int


def shell(request: HttpRequest) -> dict[str, Shell]:
    theme = request.COOKIES.get(THEME_COOKIE, THEMES[0])
    menu = menu_for(request) if request.user.is_authenticated else ()
    return {
        "shell": Shell(
            branding=current_branding(),
            theme=theme if theme in THEMES else THEMES[0],
            menu=menu,
            asset_version=asset_version(),
            decimal_places=decimal_places(),
        )
    }
