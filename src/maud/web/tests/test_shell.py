from typing import Any

import pytest
from django.apps import apps
from django.test import Client

pytestmark = pytest.mark.django_db


def save_branding(
    admin_client: Client, name: str = "Gestora Exemplo", color: str = "#8B5CF6"
) -> None:
    response = admin_client.post("/settings/branding/", {"name": name, "brand_color": color})
    assert response.status_code == 302


def test_dashboard_requires_login(client: Client) -> None:
    response = client.get("/")

    assert response.status_code == 302
    assert response["Location"].startswith("/login/")


def test_login_page_shows_the_gestora_name(client: Client, admin_client: Client) -> None:
    save_branding(admin_client, name="Atlântica Gestão")

    assert "Atlântica Gestão" in client.get("/login/").content.decode()


def test_brand_color_reaches_every_page(admin_client: Client) -> None:
    save_branding(admin_client, color="#1E3A8A")

    page = admin_client.get("/").content.decode()

    assert "--brand: #1E3A8A" in page
    assert "--on-brand: #FFFFFF" in page


def test_theme_cookie_chooses_the_light_theme(admin_client: Client) -> None:
    admin_client.cookies["theme"] = "light"

    assert 'data-theme="light"' in admin_client.get("/").content.decode()


def test_unknown_theme_falls_back_to_dark(admin_client: Client) -> None:
    admin_client.cookies["theme"] = "neon"

    assert 'data-theme="dark"' in admin_client.get("/").content.decode()


def test_decimal_places_cookie_reaches_every_screen(admin_client: Client) -> None:
    admin_client.cookies["decimal_places"] = "4"

    page = admin_client.get("/").content.decode()

    assert 'value="4" data-decimal-places' in page


def test_invalid_decimal_places_cookie_uses_two(admin_client: Client) -> None:
    admin_client.cookies["decimal_places"] = "99"

    assert 'value="12" data-decimal-places' in admin_client.get("/").content.decode()


def test_menu_hides_personalization_from_user_without_permission(
    client: Client, django_user_model: Any
) -> None:
    client.force_login(django_user_model.objects.create_user("operadora", password="x"))

    page = client.get("/").content.decode()

    assert 'href="/settings/branding/"' not in page
    assert "Só administrador" in page


def test_dashboard_shows_the_operations_panel_when_there_are_products(
    admin_client: Client, settings: Any
) -> None:
    settings.PANEL_DEMO_RETURNS = False
    usd = apps.get_model("entities", "Currency").objects.create(
        code="USD", name="US Dollar", symbol="US$"
    )
    apps.get_model("products", "Product").objects.create(
        code="GLINA-USD-01", name="Glina", base_currency=usd
    )

    page = admin_client.get("/").content.decode()

    assert "Produtos ativos" in page
    assert "<span>de 1</span>" in page
    assert "Aparece com o primeiro fechamento" in page
    assert "dados de exemplo" not in page  # fora do desenvolvimento, nada inventado
    assert "Primeiros passos" not in page


def test_dashboard_without_products_shows_first_steps(admin_client: Client) -> None:
    assert "Primeiros passos" in admin_client.get("/").content.decode()


def test_shell_assets_carry_a_version_so_the_browser_drops_old_copies(
    admin_client: Client,
) -> None:
    page = admin_client.get("/").content.decode()

    assert "/static/web/app.js?v=" in page
    assert "/static/web/app.css?v=" in page


def test_dashboard_filters_come_from_the_url(admin_client: Client) -> None:
    usd = apps.get_model("entities", "Currency").objects.create(
        code="USD", name="US Dollar", symbol="US$"
    )
    apps.get_model("products", "Product").objects.create(
        code="GLINA-USD-01", name="Glina", base_currency=usd
    )

    everything = admin_client.get("/").content.decode()
    filtered = admin_client.get("/", {"currency": "EUR", "situation": "nonsense"}).content.decode()

    assert "<span>de 1</span>" in everything
    assert "nada neste recorte" in filtered
    assert "Limpar" in filtered
    assert 'id="filter-currency"' in filtered


def active_policies(count: int) -> None:
    """`count` produtos ativos, cada um com apólice ativa (direto no banco, só para a tela)."""
    usd = apps.get_model("entities", "Currency").objects.create(
        code="USD", name="US Dollar", symbol="US$"
    )
    insurer = apps.get_model("entities", "Entity").objects.create(
        entity_kind="COMPANY", display_name="Seguradora"
    )
    for n in range(count):
        product = apps.get_model("products", "Product").objects.create(
            code=f"P-{n:03d}", name=f"Produto {n}", base_currency=usd, status="ACTIVE"
        )
        apps.get_model("products", "Policy").objects.create(
            product=product,
            policy_number=f"AP-{n:03d}",
            insurer_entity=insurer,
            currency=usd,
            effective_from="2026-01-01",
            status="ACTIVE",
        )


def test_panel_shows_five_and_the_dialog_pages_and_searches_the_pending(
    admin_client: Client,
) -> None:
    active_policies(25)

    page = admin_client.get("/").content.decode()
    first = admin_client.get("/painel/apolices/").content.decode()
    second = admin_client.get("/painel/apolices/", {"page": "2"}).content.decode()
    found = admin_client.get("/painel/apolices/", {"q": "ap-007"}).content.decode()

    assert page.count('class="link" href="/products/') == 5
    assert "Ver as 25 com pendência" in page
    assert "Página 1 de 2" in first and first.count("<tr>") == 21
    assert "Produto 0" in first  # o nome do produto vem junto da apólice
    assert "Página 2 de 2" in second
    assert "1 com pendência" in found and "AP-007" in found


def test_example_returns_only_when_turned_on(admin_client: Client, settings: Any) -> None:
    active_policies(3)
    settings.PANEL_DEMO_RETURNS = True

    page = admin_client.get("/").content.decode()

    assert "dados de exemplo" in page
    assert "vs meta" in page


def test_dialog_lists_only_policies_with_pendencies(settings: Any) -> None:
    settings.PANEL_DEMO_RETURNS = False
    from decimal import Decimal
    from types import SimpleNamespace
    from uuid import uuid4

    from maud.modules.accounts.api import PanelPolicy
    from maud.web.panel import list_context

    def policy(number: str, pendencies: tuple[str, ...]) -> PanelPolicy:
        return PanelPolicy(
            policy_id=uuid4(),
            product_id=uuid4(),
            policy_number=number,
            product_code=f"P-{number}",
            product_name=f"Produto {number}",
            currency="USD",
            effective_until=None,
            accepts_operations=True,
            operation_blockers=(),
            pendencies=pendencies,
            cost_rate_pct=Decimal("0.1"),
            target_benchmark="SOFR",
            target_spread_pct=Decimal("2"),
        )

    panel = SimpleNamespace(policies=(policy("A", ("Sem contrato.",)), policy("B", ())))

    every = list_context(panel, "", 1)  # type: ignore[arg-type]
    searched = list_context(panel, "B", 1)  # type: ignore[arg-type]

    assert [row["policy"].policy_number for row in every["rows"]] == ["A"]
    assert searched["total"] == 0


def test_every_screen_has_the_loading_skeleton(admin_client: Client) -> None:
    for url in ("/", "/products/", "/providers/"):
        page = admin_client.get(url).content.decode()
        assert 'class="page-content"' in page
        assert 'class="page-skeleton"' in page


def test_panel_is_for_every_logged_user(client: Client, django_user_model: Any) -> None:
    usd = apps.get_model("entities", "Currency").objects.create(
        code="USD", name="US Dollar", symbol="US$"
    )
    apps.get_model("products", "Product").objects.create(
        code="GLINA-USD-01", name="Glina", base_currency=usd
    )
    client.force_login(django_user_model.objects.create_user("sem-permissao", password="x"))

    assert "Produtos ativos" in client.get("/").content.decode()
    assert client.get("/painel/apolices/").status_code == 200
