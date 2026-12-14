"""Regras puras da conta da apólice. Sem Django, sem banco.

Status: DRAFT → ACTIVE | CLOSED; ACTIVE ↔ INACTIVE; ACTIVE | INACTIVE → CLOSED. CLOSED é final.
A conta vive dentro da apólice: só abre em apólice ativa e a vigência cabe na dela.
"""

from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum

from maud.shared.errors import DomainError

MAX_EXTERNAL_ID = 100


class AccountStatus(StrEnum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    CLOSED = "CLOSED"


ALLOWED_STATUS_CHANGES: dict[AccountStatus, frozenset[AccountStatus]] = {
    AccountStatus.DRAFT: frozenset({AccountStatus.ACTIVE, AccountStatus.CLOSED}),
    AccountStatus.ACTIVE: frozenset({AccountStatus.INACTIVE, AccountStatus.CLOSED}),
    AccountStatus.INACTIVE: frozenset({AccountStatus.ACTIVE, AccountStatus.CLOSED}),
    AccountStatus.CLOSED: frozenset(),
}


class AccountType(StrEnum):
    CUSTODY = "CUSTODY"
    CASH = "CASH"


class Executor(StrEnum):
    """Quem executa as operações da conta."""

    CUSTODIAN = "CUSTODIAN"
    BROKER = "BROKER"


class OrderChannel(StrEnum):
    SWIFT = "SWIFT"
    PORTAL = "PORTAL"
    EMAIL = "EMAIL"
    API = "API"


class StatementSource(StrEnum):
    SWIFT_MT535 = "SWIFT_MT535"
    SWIFT_MT940 = "SWIFT_MT940"
    FILE = "FILE"
    API = "API"
    MANUAL = "MANUAL"


class StatementFrequency(StrEnum):
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"
    MONTHLY = "MONTHLY"


class AssetIdentifier(StrEnum):
    ISIN = "ISIN"
    CUSIP = "CUSIP"
    TICKER = "TICKER"


@dataclass(frozen=True)
class AccountTerms:
    """O que a tela preenche na conta (custodiante e corretora vêm à parte)."""

    external_id: str
    # Compatibilidade temporária com chamadas internas antigas; não é persistido.
    effective_from: date | None = None
    effective_until: date | None = None
    account_type: str = AccountType.CUSTODY.value
    executed_by: str = Executor.CUSTODIAN.value
    order_channel: str = OrderChannel.SWIFT.value
    statement_source: str = StatementSource.SWIFT_MT535.value
    statement_frequency: str = StatementFrequency.DAILY.value
    asset_identifier: str = AssetIdentifier.ISIN.value
    notes: str = ""


_OPTIONS: dict[str, type[StrEnum]] = {
    "account_type": AccountType,
    "executed_by": Executor,
    "order_channel": OrderChannel,
    "statement_source": StatementSource,
    "statement_frequency": StatementFrequency,
    "asset_identifier": AssetIdentifier,
}


def validate_account(terms: AccountTerms) -> AccountTerms:
    """Número da conta obrigatório, opções conhecidas e vigência com fim depois do início."""
    external_id = terms.external_id.strip()
    if not external_id:
        raise DomainError(
            "Informe o número da conta no custodiante.", code="account_external_id_required"
        )
    if len(external_id) > MAX_EXTERNAL_ID:
        raise DomainError(
            f"Número da conta: até {MAX_EXTERNAL_ID} caracteres.",
            code="account_external_id_too_long",
        )
    for name, options in _OPTIONS.items():
        value = getattr(terms, name)
        if value not in options.__members__:
            raise DomainError(
                f"Opção desconhecida em {name}: {value}.", code="account_option_unknown"
            )
    if (
        terms.effective_from is not None
        and terms.effective_until is not None
        and terms.effective_until <= terms.effective_from
    ):
        raise DomainError(
            "O fim da vigência da conta tem de ser depois do início.", code="account_dates_invalid"
        )
    return replace(
        terms,
        external_id=external_id,
        notes=terms.notes.strip(),
    )


def check_broker(executed_by: str, has_broker: bool) -> None:
    if executed_by == Executor.BROKER and not has_broker:
        raise DomainError(
            "Quem executa é a corretora: informe a corretora principal.",
            code="account_broker_required",
        )


def check_policy_active(policy_active: bool) -> None:
    if not policy_active:
        raise DomainError(
            "Conta só se abre ou se ativa em apólice ativa.", code="account_policy_not_active"
        )


def check_within_policy(
    effective_from: date,
    effective_until: date | None,
    policy_from: date,
    policy_until: date | None,
) -> None:
    """A vigência da conta cabe dentro da vigência da apólice.

    Conta sem data final vale até a apólice acabar (ela é encerrada junto com a apólice).
    """
    starts_before = effective_from < policy_from
    ends_after = (
        policy_until is not None and effective_until is not None and effective_until > policy_until
    )
    if starts_before or ends_after:
        raise DomainError(
            "A vigência da conta tem de caber dentro da vigência da apólice.",
            code="account_outside_policy_validity",
        )


def check_editable(status: AccountStatus) -> None:
    if status is AccountStatus.CLOSED:
        raise DomainError("Conta encerrada não muda mais.", code="account_closed")


def check_identity_change(
    status: AccountStatus,
    *,
    custodian_changed: bool,
    external_changed: bool,
    currency_changed: bool = False,
) -> None:
    """Custodiante, número e moeda da conta só mudam no rascunho."""
    changed = custodian_changed or external_changed or currency_changed
    if status is not AccountStatus.DRAFT and changed:
        raise DomainError(
            "Custodiante, número e moeda da conta só mudam enquanto a conta é rascunho.",
            code="account_identity_locked",
        )


def check_status_change(
    current: AccountStatus,
    target: AccountStatus,
    *,
    policy_active: bool,
    has_custodian_fee: bool,
) -> None:
    if current is target:
        raise DomainError("A conta já está nesse status.", code="account_status_unchanged")
    if target not in ALLOWED_STATUS_CHANGES[current]:
        raise DomainError(
            f"Não dá para passar de {current.value} para {target.value}.",
            code="account_status_change_not_allowed",
        )
    if target is AccountStatus.ACTIVE:
        check_policy_active(policy_active)
        if not has_custodian_fee:
            raise DomainError(
                "Para ativar, cadastre a tabela de custo do custodiante em vigor.",
                code="account_activation_requires_custodian_fee",
            )
