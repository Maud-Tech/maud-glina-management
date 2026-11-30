from typing import Any

import pytest

from maud.modules.accounts.features.close_accounts_of_expired_policies.handler import execute
from maud.modules.accounts.features.list_account_history.handler import (
    ListAccountHistoryQuery,
)
from maud.modules.accounts.features.list_account_history.handler import (
    execute as list_history,
)
from maud.modules.accounts.models import PolicyAccount
from maud.modules.accounts.responses import AccountResponse

pytestmark = pytest.mark.django_db


def test_expired_policy_closes_its_accounts_once_by_the_system(
    policy: Any, account: AccountResponse
) -> None:
    assert execute() == 0

    policy.status = "EXPIRED"
    policy.save()

    assert execute() == 1
    assert execute() == 0
    assert PolicyAccount.objects.get().status == "CLOSED"
    entry = list_history(ListAccountHistoryQuery(policy_id=policy.id))[0]
    assert (entry.changed_by, entry.changes) == ("sistema", {"status": ["DRAFT", "CLOSED"]})
