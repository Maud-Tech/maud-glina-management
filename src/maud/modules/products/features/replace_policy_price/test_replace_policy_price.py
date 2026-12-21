from decimal import Decimal

import pytest

from maud.modules.products.features.replace_policy_price.handler import open_preliminary
from maud.modules.products.models import PolicyPrice
from maud.modules.products.responses import PolicyResponse
from maud.modules.products.testing import TODAY

pytestmark = pytest.mark.django_db


def test_first_opening_persists_preliminary_unit_price_100(policy: PolicyResponse) -> None:
    open_preliminary(policy.id, TODAY)

    price = PolicyPrice.objects.get(policy_id=policy.id, reference_date=TODAY)
    assert price.unit_price == Decimal("100.000000000000")
    assert price.status == PolicyPrice.Status.PRELIMINARY
