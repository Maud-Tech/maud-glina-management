"""Formatos da configuração de conta pagadora."""

from uuid import UUID

from ninja import Schema


class CostPaymentAccountResponse(Schema):
    policy_id: UUID
    currency: str
    account_id: UUID
