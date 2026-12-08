"""Conta da apólice como chega pela API (ADR 0013). Mesmos campos da tela (`AccountTerms`).

Também usado pela criação completa (`onboarding`), pela fachada `accounts.api`.
"""

from datetime import date
from uuid import UUID

from ninja import Schema
from pydantic import Field

from maud.modules.accounts.domain.account import (
    AccountTerms,
    AccountType,
    AssetIdentifier,
    Executor,
    OrderChannel,
    StatementFrequency,
    StatementSource,
)


class AccountTermsRequest(Schema):
    external_id: str = Field(description="Número da conta no custodiante (único por custodiante).")
    effective_from: date
    effective_until: date | None = None
    account_type: str = AccountType.CUSTODY.value
    executed_by: str = Executor.CUSTODIAN.value
    order_channel: str = OrderChannel.SWIFT.value
    cash_account_id: str = ""
    statement_source: str = StatementSource.SWIFT_MT535.value
    statement_frequency: str = StatementFrequency.DAILY.value
    asset_identifier: str = AssetIdentifier.ISIN.value
    notes: str = ""

    def to_terms(self) -> AccountTerms:
        return AccountTerms(**self.model_dump(include=set(AccountTerms.__dataclass_fields__)))


class OpenAccountRequest(AccountTermsRequest):
    custodian_id: UUID = Field(description="Prestador com papel de custodiante.")
    broker_id: UUID | None = Field(
        default=None, description="Obrigatória quando a corretora executa."
    )
    currency: str | None = Field(default=None, description="Padrão: a moeda da apólice.")
