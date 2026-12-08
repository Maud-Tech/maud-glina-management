from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps
from django.db import connection
from django.test.utils import CaptureQueriesContext

from maud.modules.accounts.conftest import provider
from maud.modules.accounts.domain.fees import FeeTerms
from maud.modules.accounts.features.change_account_status.handler import (
    ChangeAccountStatusCommand,
)
from maud.modules.accounts.features.change_account_status.handler import (
    execute as change_account_status,
)
from maud.modules.accounts.features.create_fee_schedule.handler import (
    CreateFeeScheduleCommand,
)
from maud.modules.accounts.features.create_fee_schedule.handler import (
    execute as create_fee,
)
from maud.modules.accounts.features.get_operations_panel.handler import PanelFilters, execute
from maud.modules.accounts.features.link_service_provider.handler import (
    LinkServiceProviderCommand,
)
from maud.modules.accounts.features.link_service_provider.handler import (
    execute as link,
)
from maud.modules.accounts.features.open_account.handler import OpenAccountCommand
from maud.modules.accounts.features.open_account.handler import execute as open_account
from maud.modules.accounts.responses import AccountResponse, FeeScheduleResponse
from maud.modules.accounts.testing import ACCOUNT_TERMS, CUSTODY_FEE, TODAY

pytestmark = pytest.mark.django_db


def test_panel_counts_policies_accounts_and_pendencies(
    policy: Any, account: AccountResponse
) -> None:
    panel = execute()

    assert panel.products_by_status == {"ACTIVE": 1}
    assert (panel.active_policies, panel.accepting) == (1, 0)
    assert panel.accounts_by_status == {"DRAFT": 1}
    assert panel.pendencies == 5
    assert panel.policies_with_pendencies == 1
    assert panel.has_closing is False
    assert panel.median_cost_pct is None
    assert [row.policy_number for row in panel.policies] == ["AP-0001"]


def test_panel_adds_every_provider_fee_in_force(
    actor: Any, policy: Any, account: AccountResponse, custodian_fee: FeeScheduleResponse
) -> None:
    change_account_status(
        ChangeAccountStatusCommand(actor_id=actor.id, account_id=account.id, status="ACTIVE")
    )
    manager = provider("Gestora Alfa", "ASSET_MANAGER")
    link(
        LinkServiceProviderCommand(
            actor_id=actor.id, provider_id=manager.id, role="ASSET_MANAGER", policy_id=policy.id
        )
    )
    create_fee(
        CreateFeeScheduleCommand(
            actor_id=actor.id,
            policy_id=policy.id,
            provider_id=manager.id,
            effective_from=TODAY,
            terms=FeeTerms(fixed_amount=Decimal("1200.00"), fixed_period="ANNUAL"),
        )
    )

    panel = execute()

    [row] = panel.policies
    assert row.cost_rate_pct == Decimal("0.080000")
    assert (panel.median_cost_pct, panel.lowest_cost_pct) == (Decimal("0.08"), Decimal("0.08"))
    assert [(share.role, share.rate_pct) for share in panel.cost_by_role] == [
        ("CUSTODIAN", Decimal("0.080000"))
    ]
    assert [(line.currency, line.minimums, line.fixed) for line in panel.monthly_costs] == [
        ("USD", Decimal("500.00"), Decimal("100.00"))
    ]
    assert panel.active_custodians == 1


def add_policies(actor: Any, policy: Any, custodian: Any, count: int) -> None:
    """Mais `count` apólices ativas, cada uma com conta ativa e custo do custodiante."""
    Product = apps.get_model("products", "Product")
    Policy = apps.get_model("products", "Policy")
    start = Product.objects.count()
    for n in range(start, start + count):
        product = Product.objects.create(
            code=f"EXTRA-{n}", name=f"Extra {n}", base_currency_id="USD", status="ACTIVE"
        )
        extra = Policy.objects.create(
            product=product,
            policy_number=f"AP-X{n}",
            insurer_entity_id=policy.insurer_entity_id,
            currency_id="USD",
            effective_from=policy.effective_from,
            effective_until=policy.effective_until,
            status="ACTIVE",
        )
        account = open_account(
            OpenAccountCommand(
                actor_id=actor.id,
                policy_id=extra.id,
                custodian_id=custodian.id,
                terms=ACCOUNT_TERMS.__class__(**{**ACCOUNT_TERMS.__dict__, "external_id": f"X{n}"}),
            )
        )
        create_fee(
            CreateFeeScheduleCommand(
                actor_id=actor.id, account_id=account.id, effective_from=TODAY, terms=CUSTODY_FEE
            )
        )
        change_account_status(
            ChangeAccountStatusCommand(actor_id=actor.id, account_id=account.id, status="ACTIVE")
        )


def panel_queries() -> int:
    with CaptureQueriesContext(connection) as captured:
        execute()
    return len(captured.captured_queries)


def test_panel_query_count_does_not_grow_with_policies(
    actor: Any, policy: Any, account: AccountResponse, custodian: Any
) -> None:
    add_policies(actor, policy, custodian, 2)
    few = panel_queries()
    add_policies(actor, policy, custodian, 4)
    many = panel_queries()

    assert execute().active_policies == 7
    assert many == few


def test_filters_cut_every_number_and_list_the_options(
    actor: Any, policy: Any, account: AccountResponse, custodian: Any
) -> None:
    add_policies(actor, policy, custodian, 2)

    everything = execute()
    pending = execute(PanelFilters(situation="pending"))
    by_custodian = execute(PanelFilters(custodian_id=custodian.id))
    other_currency = execute(PanelFilters(currency="EUR"))

    assert everything.active_policies == 3
    assert [o.label for o in everything.custodians] == ["Banco Custódia"]
    assert [o.value for o in everything.currencies] == ["USD"]
    assert pending.active_policies == 3  # todas sem contrato anexado
    assert by_custodian.active_policies == 3
    assert (other_currency.active_policies, other_currency.products_by_status) == (0, {})
    assert other_currency.policies == ()
