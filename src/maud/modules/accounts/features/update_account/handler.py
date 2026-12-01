"""Alterar os dados da conta. Slice de COMANDO (tela, com login).

Passo a passo:
    1. valida os dados da conta
    2. trava a conta; encerrada não muda; custodiante, número e moeda só mudam no rascunho
    3. vigência dentro da apólice; prestadores com o papel certo; número único no custodiante
    4. grava só o que mudou, com a linha de histórico na mesma transação

Status não muda aqui: é a change_account_status.
Erros: 404 account_not_found
       422 account_closed, account_identity_locked, account_currency_invalid (+ os de open_account)
       409 account_external_id_taken
"""

from dataclasses import dataclass
from uuid import UUID

from django.db import transaction

from maud.modules.accounts.domain.account import (
    AccountStatus,
    AccountTerms,
    check_broker,
    check_editable,
    check_identity_change,
    check_within_policy,
    validate_account,
)
from maud.modules.accounts.history import account_snapshot, changed_fields, record_change
from maud.modules.accounts.models import AccountChange, PolicyAccount
from maud.modules.accounts.queries import check_currency, get_account, get_policy
from maud.modules.accounts.responses import AccountResponse, account_response
from maud.modules.accounts.roles import check_broker_provider, check_custodian_provider
from maud.shared.errors import ConflictError


@dataclass(frozen=True)
class UpdateAccountCommand:
    actor_id: int
    account_id: UUID
    custodian_id: UUID
    terms: AccountTerms
    broker_id: UUID | None = None
    currency: str | None = None
    reason: str = ""


def execute(command: UpdateAccountCommand) -> AccountResponse:
    # 1. Valida
    terms = validate_account(command.terms)
    check_broker(terms.executed_by, command.broker_id is not None)

    with transaction.atomic():
        # 2. Trava; encerrada não muda; identidade só no rascunho
        account = get_account(command.account_id, for_update=True)
        currency = check_currency(command.currency) if command.currency else account.currency_id
        status = AccountStatus(account.status)
        check_editable(status)
        check_identity_change(
            status,
            custodian_changed=command.custodian_id != account.custodian_id,
            external_changed=terms.external_id != account.external_id,
            currency_changed=currency != account.currency_id,
        )

        # 3. Apólice, prestadores e número
        policy = get_policy(account.policy_id)
        check_within_policy(
            terms.effective_from,
            terms.effective_until,
            policy.effective_from,
            policy.effective_until,
        )
        if command.custodian_id != account.custodian_id:
            check_custodian_provider(command.custodian_id)
        if command.broker_id is not None and command.broker_id != account.broker_id:
            check_broker_provider(command.broker_id)
        if (
            PolicyAccount.objects.filter(
                custodian_id=command.custodian_id, external_id=terms.external_id
            )
            .exclude(pk=account.pk)
            .exists()
        ):
            raise ConflictError(
                f"O custodiante já tem a conta {terms.external_id}.",
                code="account_external_id_taken",
            )

        # 4. Grava só o que mudou
        before = account_snapshot(account)
        account.custodian_id = command.custodian_id
        account.broker_id = command.broker_id
        account.currency_id = currency
        for name in (
            "account_type",
            "external_id",
            "executed_by",
            "order_channel",
            "effective_from",
            "effective_until",
            "cash_account_id",
            "statement_source",
            "statement_frequency",
            "asset_identifier",
            "notes",
        ):
            setattr(account, name, getattr(terms, name))
        changes = changed_fields(before, account_snapshot(account))
        if changes:
            account.save()
            record_change(
                policy_id=account.policy_id,
                account_id=account.id,
                object_type=AccountChange.ObjectType.ACCOUNT,
                object_id=account.id,
                action=AccountChange.Action.UPDATED,
                changes=changes,
                actor_id=command.actor_id,
                reason=command.reason,
            )

    return account_response(account)
