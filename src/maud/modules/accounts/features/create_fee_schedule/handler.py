"""Criar a próxima versão de uma tabela de custo. Slice de COMANDO (tela, com login).

Dona da tabela: a apólice ou a conta. Cada prestador da dona tem a própria sequência de versões.
Passo a passo:
    1. valida os termos (domain/fees.py) e que há exatamente uma dona
    2. quem cobra (`provider_id`; vazio = o padrão da dona):
       apólice: a seguradora (padrão; entra no cadastro de prestadores) ou um vinculado à apólice
       conta: não pode estar encerrada; o custodiante (padrão), a corretora ou um vinculado à conta
    3. versão = última do prestador + 1; começa depois da anterior; da v2 em diante, com motivo
    4. grava (a tabela nunca muda depois) e a linha de histórico na mesma transação

Erros: 404 policy_not_found, account_not_found
       422 fee_owner_required, fee_schedule_empty, fee_amount_invalid, fee_rate_invalid,
           fee_minimum_requires_variable, fee_day_count_invalid, fee_option_unknown,
           fee_accrual_day_invalid, fee_effective_date_not_after_previous, fee_reason_required,
           account_closed, provider_archived, fee_provider_not_linked
"""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from django.db import transaction

from maud.modules.accounts.domain.account import AccountStatus, check_editable
from maud.modules.accounts.domain.fees import (
    FeeTerms,
    check_effective_date,
    check_reason,
    validate_fee_terms,
)
from maud.modules.accounts.history import as_created, fee_snapshot, record_change
from maud.modules.accounts.models import AccountChange, FeeSchedule
from maud.modules.accounts.queries import get_account, get_policy, get_provider, latest_fee
from maud.modules.accounts.responses import FeeScheduleResponse, fee_response
from maud.modules.accounts.roles import account_payers, policy_linked_payers
from maud.modules.providers.api import ensure_insurer_role, insurer_provider_id
from maud.shared.clock import get_clock
from maud.shared.errors import DomainError


@dataclass(frozen=True)
class CreateFeeScheduleCommand:
    actor_id: int
    effective_from: date
    terms: FeeTerms
    policy_id: UUID | None = None
    account_id: UUID | None = None
    provider_id: UUID | None = None
    reason: str = ""


def execute(command: CreateFeeScheduleCommand) -> FeeScheduleResponse:
    # 1. Valida
    terms = validate_fee_terms(command.terms)
    if (command.policy_id is None) == (command.account_id is None):
        raise DomainError(
            "A tabela de custo é da apólice ou da conta (uma das duas).", code="fee_owner_required"
        )

    with transaction.atomic():
        # 2. Dona e quem cobra
        if command.account_id is not None:
            account = get_account(command.account_id, for_update=True)
            check_editable(AccountStatus(account.status))
            policy_id, account_id = account.policy_id, account.id
            provider_id, currency = command.provider_id or account.custodian_id, account.currency_id
            allowed = account_payers(account)
        else:
            assert command.policy_id is not None
            policy = get_policy(command.policy_id)
            policy_id, account_id = policy.id, None
            currency = policy.currency
            allowed = policy_linked_payers(policy.id)
            insurer = insurer_provider_id(policy.insurer_entity_id)
            if command.provider_id is None or command.provider_id == insurer:
                provider_id = ensure_insurer_role(policy.insurer_entity_id, command.actor_id)
                allowed.add(provider_id)
            else:
                provider_id = command.provider_id
        if provider_id not in allowed:
            raise DomainError(
                "Esse prestador não está ligado a esta "
                f"{'conta' if account_id else 'apólice'}: vincule antes de cadastrar o custo.",
                code="fee_provider_not_linked",
            )
        if get_provider(provider_id).archived:
            raise DomainError("Prestador arquivado não ganha custo novo.", code="provider_archived")

        # 3. Versão, data e motivo
        previous = latest_fee(policy_id=policy_id, account_id=account_id, provider_id=provider_id)
        version = previous.version + 1 if previous else 1
        check_effective_date(command.effective_from, previous.effective_from if previous else None)
        reason = check_reason(version, command.reason)

        # 4. Grava + histórico
        fee = FeeSchedule.objects.create(
            policy_id=None if account_id is not None else policy_id,
            account_id=account_id,
            provider_id=provider_id,
            version=version,
            effective_from=command.effective_from,
            currency_id=currency,
            minimum_amount=terms.minimum_amount,
            fixed_amount=terms.fixed_amount,
            fixed_period=terms.fixed_period,
            variable_rate_pct=terms.variable_rate_pct,
            rate_convention=terms.rate_convention,
            day_count_basis=terms.day_count_basis,
            calculation_base=terms.calculation_base,
            accrual_frequency=terms.accrual_frequency,
            billing_frequency=terms.billing_frequency,
            prorate_partial_periods=terms.prorate_partial_periods,
            accrual_day_of_month=terms.accrual_day_of_month,
            reason=reason,
            created_by_id=command.actor_id,
            created_at=get_clock().now(),
        )
        record_change(
            policy_id=policy_id,
            account_id=account_id,
            object_type=AccountChange.ObjectType.FEE_SCHEDULE,
            object_id=fee.id,
            action=AccountChange.Action.CREATED,
            changes=as_created(fee_snapshot(fee)),
            actor_id=command.actor_id,
            reason=reason,
        )

    return fee_response(fee)
