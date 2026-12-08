from maud.config.api import api


def test_policy_position_route_is_documented_in_openapi() -> None:
    operation = api.get_openapi_schema()["paths"]["/api/v1/policies/{product_code}/positions"][
        "get"
    ]
    parameters = {parameter["name"]: parameter for parameter in operation["parameters"]}
    assert parameters["at_date"]["required"] is True
