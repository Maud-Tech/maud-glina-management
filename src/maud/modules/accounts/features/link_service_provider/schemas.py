"""Vínculo de prestador pela API (ADR 0013)."""

from uuid import UUID

from ninja import Schema
from pydantic import Field


class LinkServiceProviderRequest(Schema):
    provider_id: UUID
    role: str = Field(
        description="Papel na apólice: SECURITIZER, ASSET_MANAGER, STRUCTURER ou ADMINISTRATOR."
    )
    policy_id: UUID = Field(description="A apólice. A conta não recebe vínculo (ADR 0014).")


class ServiceLinkResponse(Schema):
    id: UUID
    provider_name: str
