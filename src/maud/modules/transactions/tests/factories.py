from dataclasses import dataclass
from datetime import date
from typing import Any

from django.apps import apps
from django.contrib.auth import get_user_model

TODAY = date(2026, 12, 11)


@dataclass(frozen=True)
class TransactionSetup:
    actor: Any
    policy: Any
    account: Any
    second_account: Any
    asset: Any
    open_fund_asset: Any
    cash_asset: Any


def create_setup() -> TransactionSetup:
    Currency = apps.get_model("entities", "Currency")
    Country = apps.get_model("entities", "Country")
    Entity = apps.get_model("entities", "Entity")
    ServiceProvider = apps.get_model("providers", "ServiceProvider")
    Product = apps.get_model("products", "Product")
    Policy = apps.get_model("products", "Policy")
    PolicyAccount = apps.get_model("accounts", "PolicyAccount")
    Asset = apps.get_model("assets", "Asset")
    usd = Currency.objects.create(code="USD", name="US Dollar", symbol="US$")
    country = Country.objects.create(code="US", name="United States", currency=usd)
    insurer = Entity.objects.create(entity_kind="COMPANY", display_name="Insurer")
    custodian_entity = Entity.objects.create(entity_kind="COMPANY", display_name="Custodian")
    custodian = ServiceProvider.objects.create(entity=custodian_entity, roles=["CUSTODIAN"])
    product = Product.objects.create(code="202612000099", name="Policy", base_currency=usd)
    policy = Policy.objects.create(
        product=product,
        policy_number="POL-TICKET",
        insurer_entity=insurer,
        currency=usd,
        effective_from=TODAY,
    )

    def account(external_id: str) -> Any:
        return PolicyAccount.objects.create(
            policy=policy,
            account_type="CUSTODY",
            external_id=external_id,
            custodian=custodian,
            currency=usd,
            executed_by="CUSTODIAN",
            order_channel="API",
            effective_from=TODAY,
            status="ACTIVE",
            statement_source="API",
            statement_frequency="DAILY",
            asset_identifier="ISIN",
        )

    asset = Asset.objects.create(
        asset_family="EQUITY",
        name="Example Equity",
        short_name="EXAMPLE",
        currency=usd,
        market_type="LISTED",
    )
    cash_asset = Asset.objects.create(
        asset_family="CASH",
        name="US Dollar Cash",
        short_name="USD",
        currency=usd,
        market_type="OTC",
    )
    apps.get_model("assets", "CashAsset").objects.create(asset=cash_asset, currency=usd)
    open_fund_asset = Asset.objects.create(
        asset_family="FUND",
        name="Example Open Fund",
        short_name="OPEN FUND",
        currency=usd,
        market_type="PRIVATE",
    )
    apps.get_model("assets", "Fund").objects.create(
        asset=open_fund_asset,
        fund_type="MUTUAL_FUND",
        fund_name="Example Open Fund",
        domicile_country=country,
        open_ended=True,
        distribution_policy="ACCUMULATING",
    )
    actor = get_user_model().objects.create_user(username="ticket-operator")
    return TransactionSetup(
        actor,
        policy,
        account("ACC-1"),
        account("ACC-2"),
        asset,
        open_fund_asset,
        cash_asset,
    )
