"""Jobs do módulo accounts, agendados em maud/jobs/schedule.py."""

from maud.modules.accounts.features.close_accounts_of_expired_policies.handler import (
    execute as close_accounts_of_expired_policies,
)

__all__ = ["close_accounts_of_expired_policies"]
