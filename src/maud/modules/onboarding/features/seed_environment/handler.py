"""Cadastro básico de um ambiente a partir de um arquivo. Slice de COMANDO (só linha de comando).

Deixa um ambiente pronto para operar: moedas, países, empresas com seus papéis de prestador,
ativos com seus preços e eventos, e produtos completos (produto, apólice, regulamento, contas e
custos), mais as contas padrão de aporte/resgate e de pagamento de custos. Serve para o teste local
e para produção: muda só o arquivo.

Regras:
    - Só cria o que falta. O que já existe nunca é alterado nem apagado; se estiver diferente do
      arquivo, a diferença sai no relatório. Rodar de novo não duplica nada.
    - Papel de prestador que falta é acrescentado; papel a mais fica.
    - Produto que já existe (pelo código) fica como está, com suas contas padrão.
    - Sem `apply`, faz tudo e desfaz no fim: mostra o que faria sem gravar.
    - Uma transação: um erro no meio desfaz tudo.
    - Cada parte grava pela slice da tela (fachada do módulo dono), nunca direto no banco.

Passo a passo:
    1. confere o arquivo inteiro antes de gravar (chaves, referências e corpo dos produtos)
    2. moedas, países e empresas (`entities`), papéis (`providers`), ativos, preços e
       eventos (`assets`)
    3. produtos pela criação completa (`set_up_product`), demais prestadores
       (`accounts`) e contas padrão (`transactions`, `accounts`)

Erros: 422 seed_file_invalid (arquivo), seed_prices_invalid (preços), e os `code` das slices.
"""

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from django.db import transaction
from pydantic import ValidationError as PydanticValidationError

from maud.modules.accounts import api as accounts_api
from maud.modules.assets import api as assets_api
from maud.modules.entities import api as entities_api
from maud.modules.onboarding.features.seed_environment.schemas import (
    AssetSeed,
    CompanySeed,
    ProductSeed,
    SeedFile,
)
from maud.modules.onboarding.features.set_up_product.handler import SetUpProductCommand
from maud.modules.onboarding.features.set_up_product.handler import (
    execute as set_up_product,
)
from maud.modules.onboarding.features.set_up_product.schemas import SetUpProductRequest
from maud.modules.products import api as products_api
from maud.modules.providers import api as providers_api
from maud.modules.transactions import api as transactions_api
from maud.shared.errors import DomainError

REFERENCE_PREFIX = "@"
ENTITY_FIELDS = frozenset({"insurer_entity_id"})


@dataclass(frozen=True)
class SeedEnvironmentCommand:
    actor_id: int
    seed: SeedFile
    apply: bool = False


@dataclass
class SeedReport:
    applied: bool
    lines: list[str] = field(default_factory=list)

    def add(self, line: str) -> None:
        self.lines.append(line)


@dataclass
class _Companies:
    entity_ids: dict[str, UUID] = field(default_factory=dict)
    provider_ids: dict[str, UUID] = field(default_factory=dict)


def _invalid(message: str) -> DomainError:
    return DomainError(f"Arquivo do cadastro básico: {message}", code="seed_file_invalid")


def _resolve(value: Any, companies: _Companies, field_name: str = "") -> Any:
    """Troca cada "@chave" pelo id: da empresa em `*_entity_id`, do prestador nos demais."""
    if isinstance(value, dict):
        return {name: _resolve(item, companies, name) for name, item in value.items()}
    if isinstance(value, list):
        return [_resolve(item, companies, field_name) for item in value]
    if isinstance(value, str) and value.startswith(REFERENCE_PREFIX):
        key = value[len(REFERENCE_PREFIX) :]
        if field_name in ENTITY_FIELDS:
            found = companies.entity_ids.get(key)
        else:
            found = companies.provider_ids.get(key)
        if found is None:
            raise _invalid(f"{field_name} aponta para {value}, que não é empresa (ou prestador).")
        return str(found)
    return value


def _check_file(seed: SeedFile) -> None:
    """1. Tudo que dá para conferir antes de gravar."""
    keys = [company.key for company in seed.companies]
    repeated = sorted({key for key in keys if keys.count(key) > 1})
    if repeated:
        raise _invalid(f"chave de empresa repetida: {', '.join(repeated)}.")
    unknown_roles = sorted(
        {role for company in seed.companies for role in company.roles} - set(providers_api.ROLES)
    )
    if unknown_roles:
        raise _invalid(f"papel desconhecido: {', '.join(unknown_roles)}.")
    # Ids de mentira só para validar o corpo; os de verdade entram depois de gravar as empresas.
    placeholder = _Companies(
        entity_ids={company.key: uuid4() for company in seed.companies},
        provider_ids={company.key: uuid4() for company in seed.companies if company.roles},
    )
    for number, product in enumerate(seed.products, start=1):
        try:
            request = SetUpProductRequest.model_validate(_resolve(product.setup, placeholder))
        except PydanticValidationError as error:
            raise _invalid(f"produto {number}: {error}") from None
        for link in product.service_links:
            _resolve(link.provider_id, placeholder, "provider_id")
            try:
                if link.fee is not None:
                    accounts_api.FeeTermsRequest.model_validate(link.fee)
            except PydanticValidationError as error:
                raise _invalid(f"produto {number}, custo de {link.role}: {error}") from None
        numbers = {account.external_id for account in request.accounts}
        for item in (*product.capital_movement_accounts, *product.cost_payment_accounts):
            if item.account not in numbers:
                raise _invalid(
                    f"produto {request.product.code}: a conta {item.account} não está em "
                    "setup.accounts."
                )


def execute(command: SeedEnvironmentCommand) -> SeedReport:
    seed = command.seed
    _check_file(seed)
    report = SeedReport(applied=command.apply)
    with transaction.atomic():
        _seed_registry(command.actor_id, seed, report)
        companies = _seed_companies(command.actor_id, seed.companies, report)
        _seed_assets(command.actor_id, seed.assets, report)
        for product in seed.products:
            _seed_product(command.actor_id, product, companies, report)
        if not command.apply:
            transaction.set_rollback(True)
    return report


def _describe(label: str, created: bool, differences: tuple[str, ...]) -> str:
    if created:
        return f"{label}: criado"
    if differences:
        return f"{label}: já existe, DIFERENTE do arquivo (não mexi): " + "; ".join(differences)
    return f"{label}: já existe"


def _seed_registry(actor: int, seed: SeedFile, report: SeedReport) -> None:
    # 2. Moedas e países
    for currency in seed.currencies:
        done = entities_api.ensure_currency(currency.code, currency.name, currency.symbol, actor)
        report.add(_describe(f"moeda {currency.code}", done.created, done.differences))
    for country in seed.countries:
        done = entities_api.ensure_country(country.code, country.name, country.currency, actor)
        report.add(_describe(f"país {country.code}", done.created, done.differences))


def _seed_companies(actor: int, companies: list[CompanySeed], report: SeedReport) -> _Companies:
    # 2. Empresas e papéis
    found = _Companies()
    for company in companies:
        done = entities_api.ensure_company(
            entities_api.CompanyData(
                display_name=company.display_name,
                legal_name=company.legal_name,
                registration_country=company.registration_country,
                registration_number=company.registration_number,
                trading_name=company.trading_name,
                incorporation_country=company.incorporation_country,
                sector=company.sector,
            ),
            actor,
        )
        label = f"empresa {company.display_name}"
        report.add(_describe(label, done.created, done.differences))
        found.entity_ids[company.key] = UUID(done.id)
        if company.roles:
            provider = providers_api.ensure_service_provider(
                UUID(done.id), tuple(company.roles), actor
            )
            found.provider_ids[company.key] = provider.id
            if provider.created:
                report.add(f"{label}: prestador criado ({', '.join(company.roles)})")
            elif provider.added_roles:
                report.add(f"{label}: papel acrescentado ({', '.join(provider.added_roles)})")
            else:
                report.add(f"{label}: prestador já tem os papéis")
    return found


def _seed_assets(actor: int, assets: list[AssetSeed], report: SeedReport) -> None:
    # 2. Ativos e preços
    prices: list[assets_api.PriceData] = []
    for asset in assets:
        done = assets_api.ensure_asset(
            assets_api.AssetData(
                identifier_type=asset.identifier_type,
                identifier=asset.identifier,
                name=asset.name,
                short_name=asset.short_name,
                currency=asset.currency,
                market_type=asset.market_type,
                asset_family=asset.asset_family,
                generic_type=asset.generic_type,
                description=asset.description,
                raw_data=asset.raw_data or None,
            ),
            actor,
        )
        report.add(_describe(f"ativo {asset.identifier}", done.created, done.differences))
        prices.extend(
            assets_api.PriceData(
                identifier_type=asset.identifier_type,
                identifier=asset.identifier,
                price_date=item.date,
                price=item.price,
                currency=asset.currency,
                price_type=item.type,
            )
            for item in asset.prices
        )
        for event in asset.events:
            done = assets_api.ensure_event(
                assets_api.EventData(
                    identifier_type=asset.identifier_type,
                    identifier=asset.identifier,
                    event_type=event.type,
                    event_date=event.event_date,
                    effective_settlement_date=event.effective_settlement_date,
                    gross_amount_per_unit=event.gross_amount_per_unit,
                    currency=asset.currency,
                ),
                actor,
            )
            label = f"evento {asset.identifier} {event.type} {event.event_date}"
            report.add(_describe(label, done.created, done.differences))
    if not prices:
        return
    try:
        done_prices = assets_api.ensure_prices(tuple(prices))
    except assets_api.PriceImportError as error:
        raise DomainError("Preços: " + " ".join(error.errors), code="seed_prices_invalid") from None
    report.add(f"preços: {done_prices.created} novos, {done_prices.existing} já existiam")
    for line in done_prices.differences:
        report.add(f"{line} (DIFERENTE do arquivo, não mexi)")


def _seed_product(
    actor: int, product: ProductSeed, companies: _Companies, report: SeedReport
) -> None:
    # 3. Produto completo e contas padrão
    request = SetUpProductRequest.model_validate(_resolve(product.setup, companies))
    code = request.product.code
    if products_api.policy_view_by_product_code(code) is not None:
        report.add(f"produto {code}: já existe (não mexi)")
        return
    created = set_up_product(SetUpProductCommand(actor_id=actor, request=request))
    policy_id = created.policy.id
    report.add(f"produto {code}: criado, situação {created.product.status}")
    accounts = {item.account.external_id: item.account for item in created.accounts}

    for link in product.service_links:
        provider_id = UUID(_resolve(link.provider_id, companies, "provider_id"))
        accounts_api.link_service_provider(actor, policy_id, provider_id, link.role)
        report.add(f"produto {code}: {link.role} = {link.provider_id}")
        if link.fee is not None:
            accounts_api.create_fee_schedule(
                actor,
                accounts_api.FeeTermsRequest.model_validate(link.fee),
                policy_id=policy_id,
                provider_id=provider_id,
            )
            report.add(f"produto {code}: custo de {link.provider_id} cadastrado")

    for item in product.capital_movement_accounts:
        transactions_api.set_capital_movement_account(
            policy_id, item.currency, accounts[item.account].id
        )
        report.add(f"produto {code}: conta de aporte e resgate em {item.currency} = {item.account}")
    for item in product.cost_payment_accounts:
        accounts_api.set_cost_payment_account(
            actor, policy_id, item.currency, accounts[item.account].id
        )
        report.add(f"produto {code}: conta pagadora de custos em {item.currency} = {item.account}")
    overview = products_api.policy_overviews(policy_id=policy_id)
    blockers = overview[0].operation_blockers if overview else ("apólice não encontrada",)
    if blockers:
        report.add(f"produto {code}: AINDA NÃO aceita operação: {', '.join(blockers)}")
    else:
        report.add(f"produto {code}: aceita operação")
