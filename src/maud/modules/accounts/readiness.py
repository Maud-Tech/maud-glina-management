"""Responde ao products se cada apólice tem conta ativa e custo da seguradora em vigor.

Registrado no products ao subir o app (`apps.py`, ADR 0012). Em lote: número fixo de consultas.
"""

from datetime import date
from uuid import UUID

from django.db.models import Count, Q

from maud.modules.accounts.domain.account import AccountStatus
from maud.modules.accounts.domain.pendencies import (
    PENDENCY_TEXT,
    PolicyRegistration,
    registration_pendencies,
)
from maud.modules.accounts.models import PolicyAccount
from maud.modules.accounts.queries import fees_in_force_bulk
from maud.modules.products.api import PolicyPendency, PolicyReadiness, PolicyReadinessRequest
from maud.modules.providers.api import provider_ids_by_entity


def policy_readiness(
    policies: list[PolicyReadinessRequest], on: date
) -> dict[UUID, PolicyReadiness]:
    policy_ids = [policy.policy_id for policy in policies]
    accounts = {
        row["policy_id"]: {"active": row["active"], "draft": row["draft"]}
        for row in PolicyAccount.objects.filter(policy_id__in=policy_ids)
        .values("policy_id")
        .annotate(
            active=Count("id", filter=Q(status=AccountStatus.ACTIVE.value)),
            draft=Count("id", filter=Q(status=AccountStatus.DRAFT.value)),
        )
    }
    insurers = provider_ids_by_entity(list({policy.insurer_entity_id for policy in policies}))
    charged = {
        (fee.policy_id, fee.provider_id)
        for fee in fees_in_force_bulk(on, policy_ids=policy_ids, account_ids=[])
    }
    result = {}
    for policy in policies:
        counts = accounts.get(policy.policy_id, {})
        active = counts.get("active", 0)
        has_insurer_fee = (
            policy.policy_id,
            insurers.get(policy.insurer_entity_id),
        ) in charged
        pendencies = registration_pendencies(
            PolicyRegistration(
                expired=policy.expired,
                effective_until=policy.effective_until,
                has_policy_contract=policy.has_policy_contract,
                has_mandate_in_force=policy.has_mandate_in_force,
                has_insurer_fee=has_insurer_fee,
                active_accounts=active,
                draft_accounts=counts.get("draft", 0),
            ),
            on,
        )
        result[policy.policy_id] = PolicyReadiness(
            has_active_account=active > 0,
            has_insurer_fee=has_insurer_fee,
            active_accounts=active,
            pendencies=tuple(
                PolicyPendency(code=item.value, message=PENDENCY_TEXT[item]) for item in pendencies
            ),
        )
    return result
