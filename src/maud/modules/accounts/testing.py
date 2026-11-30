"""Dados prontos para os testes do módulo (as fixtures ficam no conftest.py ao lado)."""

from datetime import UTC, datetime
from decimal import Decimal

from maud.modules.accounts.domain.account import AccountTerms
from maud.modules.accounts.domain.fees import FeeTerms

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
TODAY = NOW.date()

ACCOUNT_TERMS = AccountTerms(external_id="CUST-001", effective_from=TODAY)
CUSTODY_FEE = FeeTerms(
    minimum_amount=Decimal("500.00"),
    variable_rate_pct=Decimal("0.080000"),
)
