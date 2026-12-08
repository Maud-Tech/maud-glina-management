"""Criar produto, apólice, regulamento e contas numa chamada só. Slice de COMANDO (só API).

Só orquestra: cada parte é a slice da tela, pela fachada do módulo dono (ADR 0013).

Passo a passo (uma transação: ou tudo entra, ou nada):
    1. produto em rascunho
    2. apólice e, se veio, o custo da seguradora
    3. regulamento: rascunho, termos e limites e, se `publish_from`, publicação
    4. cada conta: abertura, custo do custodiante e, se pedido, ativação
    5. se `activate`, ativa o produto

Erros: os mesmos `code` das slices. A mensagem começa pela parte que falhou ("conta 2: ...").
"""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from django.db import transaction

from maud.modules.accounts import api as accounts_api
from maud.modules.onboarding.features.set_up_product.schemas import (
    AccountSetupRequest,
    AccountSetupResponse,
    SetUpProductRequest,
    SetUpProductResponse,
)
from maud.modules.products import api as products_api
from maud.shared.errors import DomainError


@dataclass(frozen=True)
class SetUpProductCommand:
    actor_id: int
    request: SetUpProductRequest


def _part[T](name: str, step: Callable[[], T]) -> T:
    """Roda uma parte e, se falhar, diz qual foi (mesmo erro, mesmo `code`)."""
    try:
        return step()
    except DomainError as error:
        raise type(error)(f"{name}: {error.message}", code=error.code) from error


def execute(command: SetUpProductCommand) -> SetUpProductResponse:
    actor, request = command.actor_id, command.request
    with transaction.atomic():
        # 1. Produto
        product = _part("produto", lambda: products_api.create_product(actor, request.product))

        # 2. Apólice + custo da seguradora
        policy_request = products_api.RegisterPolicyRequest(
            **request.policy.model_dump(exclude={"insurer_fee"})
        )
        policy = _part(
            "apólice", lambda: products_api.register_policy(actor, product.id, policy_request)
        )
        insurer_fee_terms = request.policy.insurer_fee
        insurer_fee = None
        if insurer_fee_terms is not None:
            insurer_fee = _part(
                "custo da seguradora",
                lambda: accounts_api.create_fee_schedule(
                    actor, insurer_fee_terms, policy_id=policy.id
                ),
            )

        # 3. Regulamento
        mandate = None
        mandate_request = request.mandate
        if mandate_request is not None:
            mandate = _part(
                "regulamento",
                lambda: products_api.set_up_mandate(
                    actor, product.id, mandate_request, publish_from=mandate_request.publish_from
                ),
            )

        # 4. Contas
        accounts_done = [
            _set_up_account(actor, policy.id, number, account)
            for number, account in enumerate(request.accounts, start=1)
        ]

        # 5. Ativação do produto
        if request.activate:
            product = _part(
                "ativação do produto",
                lambda: products_api.change_product_status(
                    actor, product.id, products_api.PRODUCT_ACTIVE
                ),
            )

    return SetUpProductResponse(
        product=product,
        policy=policy,
        insurer_fee=insurer_fee,
        mandate=mandate,
        accounts=accounts_done,
    )


def _set_up_account(
    actor: int, policy_id: UUID, number: int, request: AccountSetupRequest
) -> AccountSetupResponse:
    name = f"conta {number} ({request.external_id})"
    open_request = accounts_api.OpenAccountRequest(
        **request.model_dump(exclude={"custodian_fee", "activate"})
    )
    account = _part(name, lambda: accounts_api.open_account(actor, policy_id, open_request))
    fee_terms = request.custodian_fee
    fee = None
    if fee_terms is not None:
        fee = _part(
            f"custo do custodiante da {name}",
            lambda: accounts_api.create_fee_schedule(actor, fee_terms, account_id=account.id),
        )
    if request.activate:
        account = _part(
            f"ativação da {name}",
            lambda: accounts_api.change_account_status(
                actor, account.id, accounts_api.ACCOUNT_ACTIVE
            ),
        )
    return AccountSetupResponse(account=account, custodian_fee=fee)
