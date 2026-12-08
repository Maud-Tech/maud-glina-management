"""Corpo e resposta de POST /api/v1/product-setups (ADR 0013).

Cada parte é o corpo da rota do próprio recurso: quem já usa as rotas separadas monta o mesmo JSON.
"""

from datetime import date

from ninja import Schema
from pydantic import Field

from maud.modules.accounts.api import (
    AccountResponse,
    FeeScheduleResponse,
    FeeTermsRequest,
    OpenAccountRequest,
)
from maud.modules.products.api import (
    CreateProductRequest,
    MandateResponse,
    PolicyResponse,
    ProductResponse,
    RegisterPolicyRequest,
    UpdateMandateDraftRequest,
)


class PolicySetupRequest(RegisterPolicyRequest):
    insurer_fee: FeeTermsRequest | None = Field(
        default=None, description="Custo da seguradora (cobrado da apólice)."
    )


class MandateSetupRequest(UpdateMandateDraftRequest):
    publish_from: date | None = Field(
        default=None, description="Publica valendo desta data. Vazio: fica em rascunho."
    )


class AccountSetupRequest(OpenAccountRequest):
    custodian_fee: FeeTermsRequest | None = Field(
        default=None, description="Custo do custodiante (obrigatório para ativar a conta)."
    )
    activate: bool = False


class SetUpProductRequest(Schema):
    product: CreateProductRequest
    policy: PolicySetupRequest
    mandate: MandateSetupRequest | None = None
    accounts: list[AccountSetupRequest] = Field(default_factory=list)
    activate: bool = Field(
        default=False, description="Ativa o produto no fim (exige regulamento publicado)."
    )


class AccountSetupResponse(Schema):
    account: AccountResponse
    custodian_fee: FeeScheduleResponse | None


class SetUpProductResponse(Schema):
    product: ProductResponse
    policy: PolicyResponse
    insurer_fee: FeeScheduleResponse | None
    mandate: MandateResponse | None
    accounts: list[AccountSetupResponse]
