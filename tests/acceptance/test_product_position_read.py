from maud.config.api import api


def test_product_position_route_is_the_canonical_position_read() -> None:
    operation = api.get_openapi_schema()["paths"]["/api/v1/products/{product_code}/positions"][
        "get"
    ]
    parameters = {parameter["name"]: parameter for parameter in operation["parameters"]}

    assert operation.get("deprecated", False) is False
    assert parameters["at_date"]["required"] is True


def test_legacy_policy_position_route_is_deprecated() -> None:
    operation = api.get_openapi_schema()["paths"]["/api/v1/policies/{product_code}/positions"][
        "get"
    ]

    assert operation["deprecated"] is True


def test_product_price_routes_are_canonical() -> None:
    paths = api.get_openapi_schema()["paths"]

    assert paths["/api/v1/products/{product_code}/price"]["get"].get("deprecated", False) is False
    assert paths["/api/v1/products/{product_code}/prices"]["get"].get("deprecated", False) is False
    assert (
        paths["/api/v1/products/{product_code}/daily-prices"]["get"].get("deprecated", False)
        is False
    )
    assert paths["/api/v1/policies/{product_code}/price"]["get"]["deprecated"] is True
