"""Abrir uma conta da apólice (nasce em rascunho). Slice de COMANDO (tela, com login).

Passo a passo:
    1. valida os dados da conta (domain/account.py)
    2. a apólice existe e está ativa; a conta não possui vigência própria
    3. custodiante e corretora são prestadores ativos com o papel certo; corretora obrigatória
       quando é ela quem executa
    4. número da conta único no custodiante; moeda escolhida (vazia = a da apólice)
    5. grava a conta em rascunho e a linha de histórico na mesma transação

Erros: 404 policy_not_found
       422 account_external_id_required, account_external_id_too_long, account_option_unknown,
           account_dates_invalid, account_policy_not_active, account_outside_policy_validity,
           provider_not_found, provider_archived, provider_role_missing, account_broker_required,
           account_currency_invalid
       409 account_external_id_taken
"""

from dataclasses import dataclass
from uuid import UUID

from django.db import transaction

from maud.modules.accounts.domain.account import (
    AccountStatus,
    AccountTerms,
    check_broker,
    check_policy_active,
    check_within_policy,
    validate_account,
)
from maud.modules.accounts.history import account_snapshot, as_created, record_change
from maud.modules.accounts.models import AccountChange, PolicyAccount
from maud.modules.accounts.queries import check_currency, get_policy
from maud.modules.accounts.responses import AccountResponse, account_response
from maud.modules.accounts.roles import check_broker_provider, check_custodian_provider
from maud.modules.products.api import POLICY_ACTIVE
from maud.shared.errors import ConflictError


@dataclass(frozen=True)
class OpenAccountCommand:
    actor_id: int
    policy_id: UUID
    custodian_id: UUID
    terms: AccountTerms
    broker_id: UUID | None = None
    currency: str | None = None


def execute(command: OpenAccountCommand) -> AccountResponse:
    # 1. Valida
    terms = validate_account(command.terms)
    check_broker(terms.executed_by, command.broker_id is not None)

    # 2. Apólice ativa; vigência dentro da dela
    policy = get_policy(command.policy_id)
    check_policy_active(policy.status == POLICY_ACTIVE)
    effective_from = terms.effective_from or policy.effective_from
    effective_until = (
        terms.effective_until if terms.effective_from is not None else policy.effective_until
    )
    check_within_policy(
        effective_from, effective_until, policy.effective_from, policy.effective_until
    )

    # 3. Prestadores com o papel certo
    check_custodian_provider(command.custodian_id)
    if command.broker_id is not None:
        check_broker_provider(command.broker_id)

    currency = check_currency(command.currency) if command.currency else policy.currency

    with transaction.atomic():
        # 4. Número único no custodiante
        if PolicyAccount.objects.filter(
            custodian_id=command.custodian_id, external_id=terms.external_id
        ).exists():
            raise ConflictError(
                f"O custodiante já tem a conta {terms.external_id}.",
                code="account_external_id_taken",
            )

        # 5. Grava em rascunho + histórico
        account = PolicyAccount.objects.create(
            policy_id=policy.id,
            custodian_id=command.custodian_id,
            broker_id=command.broker_id,
            currency_id=currency,
            status=AccountStatus.DRAFT.value,
            account_type=terms.account_type,
            external_id=terms.external_id,
            executed_by=terms.executed_by,
            order_channel=terms.order_channel,
            statement_source=terms.statement_source,
            statement_frequency=terms.statement_frequency,
            asset_identifier=terms.asset_identifier,
            notes=terms.notes,
        )
        record_change(
            policy_id=policy.id,
            account_id=account.id,
            object_type=AccountChange.ObjectType.ACCOUNT,
            object_id=account.id,
            action=AccountChange.Action.CREATED,
            changes=as_created(account_snapshot(account)),
            actor_id=command.actor_id,
        )

    return account_response(account)
