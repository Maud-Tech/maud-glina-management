"""Rotas das telas de posições e processamento."""

from django.urls import path

from maud.modules.positions.features.close_and_process_day.page import close_and_process_day
from maud.modules.positions.features.enqueue_processing_batch.page import enqueue_processing_batch
from maud.modules.positions.features.get_available_position.page import available_position
from maud.modules.positions.features.preview_daily_processing.page import daily_processing
from maud.modules.positions.features.process_daily_range.page import process_range
from maud.modules.positions.features.schedule_cost_payment.page import cost_payments
from maud.modules.positions.features.view_policy_holdings.page import policy_holdings
from maud.modules.positions.features.view_policy_statement.page import policy_statement
from maud.modules.positions.features.view_product_metrics.page import product_metrics

urlpatterns = [
    path(
        "positions/policies/<uuid:policy_id>/available/",
        available_position,
        name="positions_available_position",
    ),
    path("costs/", cost_payments, name="positions_cost_payments"),
    path("processing/", daily_processing, name="positions_daily_processing"),
    path(
        "processing/batch/",
        enqueue_processing_batch,
        name="positions_enqueue_batch",
    ),
    path(
        "processing/<uuid:policy_id>/run/",
        process_range,
        name="positions_process_range",
    ),
    path(
        "processing/<uuid:policy_id>/close/",
        close_and_process_day,
        name="positions_close_and_process_day",
    ),
    path("analysis/metrics/", product_metrics, name="positions_metrics"),
    path("analysis/positions/", policy_holdings, name="positions_holdings"),
    path("analysis/statement/", policy_statement, name="positions_statement"),
]
