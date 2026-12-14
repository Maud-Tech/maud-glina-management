"""Rotas das telas de posições e processamento."""

from django.urls import path

from maud.modules.positions.features.preview_daily_processing.page import daily_processing

urlpatterns = [path("processing/", daily_processing, name="positions_daily_processing")]
