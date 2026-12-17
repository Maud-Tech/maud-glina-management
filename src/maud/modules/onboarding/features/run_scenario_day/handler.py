"""Executar um dia do roteiro de teste de processamento. Slice de COMANDO (só linha de comando).

Serve ao teste gestão x mcore (`local-test/PROCESSING-TEST.md`): a mesma apólice processada dia
a dia com um roteiro fixo. Nada aqui é regra de negócio: cada passo chama a slice da tela.

Passo a passo de um dia D (o dia aberto da apólice):
    1. `open_first_day`: sem dia aberto ainda, abre o primeiro dia do roteiro
    2. `close_day`: confere que os aportes e resgates do dia já chegaram do passivo (eles
       nascem lá e entram pelo caminho real), lança as compras e vendas do dia que ainda não
       foram lançadas e fecha e processa o dia, como o menu de Processamento

Rodar de novo não duplica boleta: cada uma leva o localizador `roteiro:<produto>:<data>:<n>`.

Erros: 422 scenario_invalid, scenario_day_mismatch, scenario_capital_missing,
       scenario_processing_failed e os `code` das slices chamadas.
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from maud.modules.accounts import api as accounts_api
from maud.modules.assets import api as assets_api
from maud.modules.onboarding.features.run_scenario_day.schemas import ScenarioFile, TradeStep
from maud.modules.positions import api as positions_api
from maud.modules.products import api as products_api
from maud.modules.transactions import api as transactions_api
from maud.shared.errors import DomainError

SOURCE = "scenario"
CENT = Decimal("0.01")
ASSET_IDENTIFIER_TYPE = "INTERNAL"


@dataclass(frozen=True)
class ScenarioDay:
    processing_date: date | None
    status: str


@dataclass(frozen=True)
class ClosedDay:
    closing: positions_api.ClosingView
    created_trades: int
    capital_movements: int


@dataclass(frozen=True)
class _Context:
    policy_id: UUID
    account_id: UUID
    cash_asset_id: UUID


def _invalid(message: str, code: str = "scenario_invalid") -> DomainError:
    return DomainError(f"Roteiro: {message}", code=code)


def _context(scenario: ScenarioFile) -> _Context:
    policy = products_api.policy_view_by_product_code(scenario.product_code)
    if policy is None:
        raise _invalid(f"produto {scenario.product_code} não existe. Rode o cadastro básico.")
    account = next(
        (
            item
            for item in accounts_api.policy_account_options(policy.id)
            if item.external_id == scenario.account
        ),
        None,
    )
    if account is None:
        raise _invalid(f"conta {scenario.account} não é da apólice.")
    cash = assets_api.cash_asset_id(scenario.currency)
    if cash is None:
        raise _invalid(f"moeda {scenario.currency} sem ativo de caixa.")
    return _Context(policy.id, account.id, cash)


def current_day(scenario: ScenarioFile) -> ScenarioDay:
    """O dia aberto (ou fechado) da apólice; sem dia ainda, `processing_date` vazio."""
    context = _context(scenario)
    state = transactions_api.processing_state(context.policy_id)
    if state is None:
        return ScenarioDay(None, "NONE")
    return ScenarioDay(state.processing_date, state.status)


def open_first_day(actor_id: int, scenario: ScenarioFile) -> ScenarioDay:
    # 1. Primeiro dia do roteiro
    context = _context(scenario)
    if transactions_api.processing_state(context.policy_id) is None:
        transactions_api.initialize_processing_day(
            context.policy_id, processing_date=scenario.start_date, actor_id=actor_id
        )
    return current_day(scenario)


def close_day(actor_id: int, scenario: ScenarioFile, on: date) -> ClosedDay:
    # 2. Confere, lança e processa o dia aberto
    context = _context(scenario)
    state = transactions_api.processing_state(context.policy_id)
    if state is None or state.status != "OPEN" or state.processing_date != on:
        found = "nenhum" if state is None else f"{state.processing_date} ({state.status})"
        raise _invalid(f"o dia aberto é {found}, não {on}.", code="scenario_day_mismatch")
    expected = sum(1 for item in scenario.capital_movements if item.date == on)
    arrived = transactions_api.capital_movement_ticket_count(context.policy_id, on)
    if arrived < expected:
        raise _invalid(
            f"{on}: chegaram {arrived} de {expected} aportes/resgates do passivo.",
            code="scenario_capital_missing",
        )
    done = transactions_api.ticket_locators(context.policy_id, SOURCE)
    created = 0
    for number, trade in enumerate(scenario.trades, start=1):
        locator = f"roteiro:{scenario.product_code}:{trade.date.isoformat()}:{number}"
        if trade.date != on or locator in done:
            continue
        asset_id = assets_api.asset_id_by_identifier(ASSET_IDENTIFIER_TYPE, trade.asset)
        if asset_id is None:
            raise _invalid(f"ativo {trade.asset} não cadastrado. Rode o cadastro básico.")
        transactions_api.create_ticket(
            actor_id=actor_id,
            policy_id=context.policy_id,
            transaction_type=trade.side,
            operation_date=on,
            settlement_date=on,
            legs=_legs(trade, context, asset_id),
            source_provider=SOURCE,
            source_locator=locator,
        )
        created += 1
    result = positions_api.close_and_process_day(actor_id, context.policy_id)
    closing = positions_api.daily_closing(context.policy_id, on)
    if result.status != "COMPLETED" or closing is None:
        raise _invalid(
            f"{on}: processamento {result.status}: {result.error_code} {result.error_message}",
            code="scenario_processing_failed",
        )
    return ClosedDay(closing, created, arrived)


def _legs(
    trade: TradeStep, context: _Context, asset_id: UUID
) -> tuple[transactions_api.LegData, ...]:
    """Perna do ativo e perna de caixa na mesma conta; financeiro = quantidade × PU em centavos."""
    financial = (trade.quantity * trade.unit_price).quantize(CENT, rounding=ROUND_HALF_UP)
    sign = 1 if trade.side == "BUY" else -1
    return (
        transactions_api.LegData(
            account_id=context.account_id,
            asset_id=asset_id,
            quantity=sign * trade.quantity,
            unit_price=trade.unit_price,
            financial_amount=financial,
        ),
        transactions_api.LegData(
            account_id=context.account_id,
            asset_id=context.cash_asset_id,
            quantity=-sign * financial,
        ),
    )
