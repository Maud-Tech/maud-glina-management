"""Responde ao products se cada apólice tem conta ativa e custo da seguradora em vigor.

Registrado no products ao subir o app (`apps.py`, ADR 0012). Em lote: número fixo de consultas.
"""

from datetime import date
from uuid import UUID

from maud.modules.accounts.domain.account import AccountStatus
from maud.modules.accounts.models import PolicyAccount
from maud.modules.accounts.queries import fees_in_force_bulk
from maud.modules.products.api import PolicyReadiness
from maud.modules.providers.api import provider_ids_by_entity


def policy_readiness(policies: list[tuple[UUID, UUID]], on: date) -> dict[UUID, PolicyReadiness]:
    policy_ids = [policy_id for policy_id, _ in policies]
    with_account = set(
        PolicyAccount.objects.filter(
            policy_id__in=policy_ids, status=AccountStatus.ACTIVE.value
        ).values_list("policy_id", flat=True)
    )
    insurers = provider_ids_by_entity(list({entity for _, entity in policies}))
    charged = {
        (fee.policy_id, fee.provider_id)
        for fee in fees_in_force_bulk(on, policy_ids=policy_ids, account_ids=[])
    }
    return {
        policy_id: PolicyReadiness(
            has_active_account=policy_id in with_account,
            has_insurer_fee=(policy_id, insurers.get(entity)) in charged,
        )
        for policy_id, entity in policies
    }
