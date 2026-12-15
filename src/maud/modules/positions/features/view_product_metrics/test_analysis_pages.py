from typing import Any

import pytest
from django.urls import reverse

from maud.modules.positions.tests.factories import create_closing
from maud.modules.transactions.tests.factories import TODAY, create_setup

pytestmark = pytest.mark.django_db


def test_analysis_pages_render_current_closing(admin_client: Any) -> None:
    setup = create_setup()
    create_closing(setup, TODAY, nav="10000", shares="100", unit_price="100")

    cases = (
        ("positions_metrics", "view_product_metrics/page.html"),
        ("positions_holdings", "view_policy_holdings/page.html"),
        ("positions_statement", "view_policy_statement/page.html"),
    )
    for url_name, template_suffix in cases:
        response = admin_client.get(reverse(url_name), {"policy": setup.policy.id})
        assert response.status_code == 200
        assert any(
            template.name and template.name.endswith(template_suffix)
            for template in response.templates
        )


def test_metrics_page_labels_initial_unit_price_base(admin_client: Any) -> None:
    setup = create_setup()
    create_closing(setup, TODAY, nav="83340", shares="1000", unit_price="83.34")

    response = admin_client.get(reverse("positions_metrics"), {"policy": setup.policy.id})

    assert response.status_code == 200
    assert "cota inicial 100 até" in response.content.decode()
    assert "-16,66%" in response.content.decode()
