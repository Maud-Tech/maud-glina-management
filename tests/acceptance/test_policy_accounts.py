"""Aceitação: contas e prestadores da apólice (task de cadastro de contas e prestadores).

Regras combinadas com o time em 30/11/2026:
- a seguradora da apólice entra no cadastro de prestadores com o papel de seguradora;
- cada conta tem um custodiante (com o papel) e, se for o caso, uma corretora principal;
- a conta nasce em rascunho, na moeda da apólice, e só ativa com o custo do custodiante em vigor;
- custo do custodiante: mínimo (piso), variável linear em base de 252 dias, provisão diária;
- custo muda só por versão nova, com início depois da anterior e motivo;
- apólice expirada encerra as contas dela;
- toda alteração fica no histórico, com quem fez e o motivo.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps

from maud.modules.accounts.domain.account import AccountTerms
from maud.modules.accounts.domain.fees import FeeTerms
from maud.modules.accounts.features.change_account_status.handler import (
    ChangeAccountStatusCommand,
)
from maud.modules.accounts.features.change_account_status.handler import (
    execute as change_account_status,
)
from maud.modules.accounts.features.close_accounts_of_expired_policies.handler import (
    execute as close_accounts_of_expired_policies,
)
from maud.modules.accounts.features.create_fee_schedule.handler import (
    CreateFeeScheduleCommand,
)
from maud.modules.accounts.features.create_fee_schedule.handler import (
    execute as create_fee_schedule,
)
from maud.modules.accounts.features.list_account_history.handler import (
    ListAccountHistoryQuery,
)
from maud.modules.accounts.features.list_account_history.handler import (
    execute as list_account_history,
)
from maud.modules.accounts.features.list_policy_accounts.handler import (
    ListPolicyAccountsQuery,
)
from maud.modules.accounts.features.list_policy_accounts.handler import (
    execute as list_policy_accounts,
)
from maud.modules.accounts.features.open_account.handler import OpenAccountCommand
from maud.modules.accounts.features.open_account.handler import execute as open_account
from maud.modules.products.features.create_product.handler import CreateProductCommand
from maud.modules.products.features.create_product.handler import execute as create_product
from maud.modules.products.features.expire_policy.handler import ExpirePolicyCommand
from maud.modules.products.features.expire_policy.handler import execute as expire_policy
from maud.modules.products.features.register_policy.handler import RegisterPolicyCommand
from maud.modules.products.features.register_policy.handler import execute as register_policy
from maud.modules.providers.features.list_service_providers.handler import (
    ListServiceProvidersQuery,
)
from maud.modules.providers.features.list_service_providers.handler import (
    execute as list_providers,
)
from maud.modules.providers.features.register_service_provider.handler import (
    RegisterServiceProviderCommand,
)
from maud.modules.providers.features.register_service_provider.handler import (
    execute as register_provider,
)
from maud.shared.clock import FixedClock, use_clock
from maud.shared.errors import DomainError

pytestmark = pytest.mark.django_db

START = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


@pytest.fixture
def clock() -> Iterator[FixedClock]:
    with use_clock(FixedClock(START)) as fixed:
        assert isinstance(fixed, FixedClock)
        yield fixed


@pytest.fixture
def operator(django_user_model: Any) -> Any:
    return django_user_model.objects.create_user("operadora")


def company(name: str) -> Any:
    return apps.get_model("entities", "Entity").objects.create(
        entity_kind="COMPANY", display_name=name
    )


def test_policy_accounts_are_kept_with_custodian_costs_and_close_with_the_policy(
    clock: FixedClock, operator: Any
) -> None:
    today = START.date()
    actor = operator.id
    apps.get_model("entities", "Currency").objects.create(code="USD", name="US Dollar", symbol="$")

    # Apólice: a seguradora vira prestador com o papel de seguradora
    product = create_product(CreateProductCommand(actor_id=actor, code="GLINA-01", name="Glina"))
    policy = register_policy(
        RegisterPolicyCommand(
            actor_id=actor,
            product_id=product.id,
            policy_number="AP-1",
            insurer_entity_id=company("Seguradora").id,
            effective_from=today,
        )
    )
    assert [p.name for p in list_providers(ListServiceProvidersQuery(role="INSURER"))] == [
        "Seguradora"
    ]

    # Custodiante cadastrado como prestador; conta nasce em rascunho, em USD
    custodian = register_provider(
        RegisterServiceProviderCommand(
            actor_id=actor, entity_id=company("Banco").id, roles=("CUSTODIAN",)
        )
    )
    account = open_account(
        OpenAccountCommand(
            actor_id=actor,
            policy_id=policy.id,
            custodian_id=custodian.id,
            terms=AccountTerms(external_id="123-456", effective_from=today),
        )
    )
    assert (account.status, account.currency) == ("DRAFT", "USD")

    # Sem custo do custodiante não ativa; com custo (mínimo + variável linear 252), ativa
    with pytest.raises(DomainError):
        change_account_status(
            ChangeAccountStatusCommand(actor_id=actor, account_id=account.id, status="ACTIVE")
        )
    fee = create_fee_schedule(
        CreateFeeScheduleCommand(
            actor_id=actor,
            account_id=account.id,
            effective_from=today,
            terms=FeeTerms(minimum_amount=Decimal("500.00"), variable_rate_pct=Decimal("0.08")),
        )
    )
    assert (fee.rate_convention, fee.day_count_basis, fee.accrual_frequency) == (
        "LINEAR",
        252,
        "DAILY",
    )
    change_account_status(
        ChangeAccountStatusCommand(actor_id=actor, account_id=account.id, status="ACTIVE")
    )

    # Custo muda por versão nova, com motivo
    clock.advance(timedelta(days=10))
    create_fee_schedule(
        CreateFeeScheduleCommand(
            actor_id=actor,
            account_id=account.id,
            effective_from=today + timedelta(days=31),
            terms=FeeTerms(minimum_amount=Decimal("400.00"), variable_rate_pct=Decimal("0.07")),
            reason="renegociado",
        )
    )
    assert list_policy_accounts(ListPolicyAccountsQuery(policy_id=policy.id))[0].fee_version == 1

    # Apólice expira: a conta é encerrada pelo sistema
    expire_policy(ExpirePolicyCommand(actor_id=actor, policy_id=policy.id, reason="fim"))
    assert close_accounts_of_expired_policies() == 1
    assert list_policy_accounts(ListPolicyAccountsQuery(policy_id=policy.id))[0].status == "CLOSED"

    # Tudo no histórico
    history = list_account_history(ListAccountHistoryQuery(policy_id=policy.id))
    assert history[0].changed_by == "sistema"
    assert any(entry.reason == "renegociado" for entry in history)
