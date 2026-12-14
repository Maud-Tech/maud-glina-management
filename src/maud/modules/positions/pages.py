"""Rotas das telas de posições e processamento."""

from django.urls import path

from maud.modules.positions.features.preview_daily_processing.page import daily_processing
from maud.modules.positions.features.process_daily_range.page import process_range

urlpatterns = [
    path("processing/", daily_processing, name="positions_daily_processing"),
    path(
        "processing/<uuid:policy_id>/run/",
        process_range,
        name="positions_process_range",
    ),
]
