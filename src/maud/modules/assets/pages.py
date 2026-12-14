"""Rotas públicas de tela; cada cadastro possui lista, criação e edição separadas."""

from django.urls import path

from maud.modules.assets.features.list_asset_prices.page import (
    price_import,
    price_list,
    price_template,
)
from maud.modules.assets.features.list_registrations.page import registration_list
from maud.modules.assets.features.save_registration.page import registration_edit
from maud.modules.assets.registrations import REGISTRY

urlpatterns = [
    path("assets/prices/", price_list, name="assets_prices_list"),
    path("assets/prices/import/", price_import, name="assets_prices_import"),
    path("assets/prices/template/", price_template, name="assets_prices_template"),
]
for resource in REGISTRY:
    if resource == "prices":
        urlpatterns.extend(
            [
                path(
                    "assets/prices/new/",
                    registration_edit,
                    {"resource": resource},
                    name="assets_prices_new",
                ),
                path(
                    "assets/prices/<str:pk>/",
                    registration_edit,
                    {"resource": resource},
                    name="assets_prices_edit",
                ),
            ]
        )
        continue
    prefix = "assets/" + resource + "/"
    urlpatterns.extend(
        [
            path(
                prefix,
                registration_list,
                {"resource": resource},
                name="assets_" + resource + "_list",
            ),
            path(
                prefix + "new/",
                registration_edit,
                {"resource": resource},
                name="assets_" + resource + "_new",
            ),
            path(
                prefix + "<str:pk>/",
                registration_edit,
                {"resource": resource},
                name="assets_" + resource + "_edit",
            ),
        ]
    )
