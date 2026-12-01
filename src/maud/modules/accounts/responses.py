"""Formatos de saída comuns às slices do módulo."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from ninja import Schema

from maud.modules.accounts.domain.fees import FeeTerms
from maud.modules.accounts.models import FeeSchedule, PolicyAccount


class AccountResponse(Schema):
    id: UUID
    policy_id: UUID
    account_type: str
    external_id: str
    custodian_id: UUID
    broker_id: UUID | None
    currency: str
    executed_by: str
    order_channel: str
    effective_from: date
    effective_until: date | None
    status: str
    cash_account_id: str
    statement_source: str
    statement_frequency: str
    asset_identifier: str
    notes: str


class FeeScheduleResponse(Schema):
    id: UUID
    policy_id: UUID | None
    account_id: UUID | None
    provider_id: UUID
    version: int
    effective_from: date
    currency: str
    minimum_amount: Decimal | None
    fixed_amount: Decimal | None
    fixed_period: str
    variable_rate_pct: Decimal | None
    rate_convention: str
    day_count_basis: int
    calculation_base: str
    accrual_frequency: str
    billing_frequency: str
    prorate_partial_periods: bool
    accrual_day_of_month: int | None
    reason: str
    created_at: datetime


def account_response(account: PolicyAccount) -> AccountResponse:
    return AccountResponse(
        id=account.id,
        policy_id=account.policy_id,
        account_type=account.account_type,
        external_id=account.external_id,
        custodian_id=account.custodian_id,
        broker_id=account.broker_id,
        currency=account.currency_id,
        executed_by=account.executed_by,
        order_channel=account.order_channel,
        effective_from=account.effective_from,
        effective_until=account.effective_until,
        status=account.status,
        cash_account_id=account.cash_account_id,
        statement_source=account.statement_source,
        statement_frequency=account.statement_frequency,
        asset_identifier=account.asset_identifier,
        notes=account.notes,
    )


def fee_response(fee: FeeSchedule) -> FeeScheduleResponse:
    return FeeScheduleResponse(
        id=fee.id,
        policy_id=fee.policy_id,
        account_id=fee.account_id,
        provider_id=fee.provider_id,
        version=fee.version,
        effective_from=fee.effective_from,
        currency=fee.currency_id,
        minimum_amount=fee.minimum_amount,
        fixed_amount=fee.fixed_amount,
        fixed_period=fee.fixed_period,
        variable_rate_pct=fee.variable_rate_pct,
        rate_convention=fee.rate_convention,
        day_count_basis=fee.day_count_basis,
        calculation_base=fee.calculation_base,
        accrual_frequency=fee.accrual_frequency,
        billing_frequency=fee.billing_frequency,
        prorate_partial_periods=fee.prorate_partial_periods,
        accrual_day_of_month=fee.accrual_day_of_month,
        reason=fee.reason,
        created_at=fee.created_at,
    )


def fee_terms(fee: FeeSchedule) -> FeeTerms:
    return FeeTerms(
        minimum_amount=fee.minimum_amount,
        fixed_amount=fee.fixed_amount,
        fixed_period=fee.fixed_period,
        variable_rate_pct=fee.variable_rate_pct,
        rate_convention=fee.rate_convention,
        day_count_basis=fee.day_count_basis,
        calculation_base=fee.calculation_base,
        accrual_frequency=fee.accrual_frequency,
        billing_frequency=fee.billing_frequency,
        prorate_partial_periods=fee.prorate_partial_periods,
        accrual_day_of_month=fee.accrual_day_of_month,
    )
