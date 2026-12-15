from maud.web.navigation import MENU


def test_dashboard_is_a_direct_navigation_item() -> None:
    dashboard = MENU[0]

    assert dashboard.label == "Painel"
    assert dashboard.direct is True
    assert tuple(item.label for item in dashboard.items) == ("Painel",)


def test_operation_groups_tickets_processing_and_trading() -> None:
    operation = next(group for group in MENU if group.label == "Operação")

    assert tuple(item.label for item in operation.items) == (
        "Boletas",
        "Processamento",
        "Custos",
        "Casas de negociação",
        "Listagens",
    )
    assert all(group.label != "Negociação" for group in MENU)
