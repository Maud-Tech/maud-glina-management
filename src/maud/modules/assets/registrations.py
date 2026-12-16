"""Formulários e metadados dos cadastros do módulo; escrita só pelo handler."""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from typing import Any, cast

from django import forms
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.forms.models import BaseModelFormSet

from maud.modules.assets.models import (
    Asset,
    AssetClassification,
    AssetEvent,
    AssetIdentifier,
    AssetListing,
    AssetPrice,
    CashAsset,
    DebtInstrument,
    Equity,
    Fund,
    GenericAsset,
    TradingVenue,
)
from maud.modules.entities.api import reference_queryset

LABELS = {
    "code": "Código",
    "name": "Nome",
    "symbol": "Símbolo",
    "decimal_places": "Casas decimais",
    "active": "Ativo",
    "currency": "Moeda",
    "entity_kind": "Natureza",
    "display_name": "Nome de exibição",
    "registration_country": "País de registro",
    "registration_number": "Número de registro",
    "notes": "Observações",
    "full_name": "Nome completo",
    "birth_date": "Data de nascimento",
    "birth_country": "País de nascimento",
    "residence_country": "País de residência",
    "nationality_country": "Nacionalidade",
    "legal_name": "Razão social",
    "trading_name": "Nome fantasia",
    "incorporation_country": "País de constituição",
    "sector": "Setor",
    "entity": "Pessoa",
    "address_type": "Tipo de endereço",
    "address_line_1": "Endereço",
    "address_line_2": "Complemento",
    "address_line_3": "Complemento adicional",
    "locality": "Cidade",
    "administrative_area": "Estado / província",
    "postal_code": "Código postal",
    "country": "País",
    "formatted_address": "Endereço formatado",
    "is_primary": "Principal",
    "contact_type": "Tipo de contato",
    "value": "Valor",
    "asset_family": "Família",
    "short_name": "Nome curto",
    "issuer_entity": "Emissor",
    "country_of_risk": "País de risco",
    "market_type": "Mercado",
    "description": "Descrição",
    "status": "Situação",
    "metadata": "Dados complementares (JSON)",
    "asset": "Ativo",
    "trading_venue": "Casa de negociação",
    "ticker": "Ticker",
    "identifier_type": "Tipo de identificador",
    "equity_type": "Tipo de renda variável",
    "instrument_type": "Instrumento",
    "debt_type": "Tipo de dívida",
    "guarantor_entity": "Garantidor",
    "insurer_entity": "Seguradora",
    "issue_date": "Data de emissão",
    "maturity_date": "Vencimento",
    "minimum_lot": "Lote mínimo",
    "coupon_type": "Tipo de cupom",
    "coupon_rate": "Taxa do cupom (%)",
    "reference_rate": "Indexador",
    "seniority": "Senioridade",
    "secured": "Com garantia",
    "perpetual": "Perpétuo",
    "callable": "Resgatável pelo emissor",
    "putable": "Resgatável pelo investidor",
    "convertible": "Conversível",
    "fund_type": "Tipo de fundo",
    "fund_name": "Nome do fundo",
    "share_class": "Classe de cotas",
    "parent_fund": "Fundo pai",
    "domicile_country": "País de domicílio",
    "manager_entity": "Gestor",
    "administrator_entity": "Administrador",
    "custodian_entity": "Custodiante",
    "legal_structure": "Estrutura jurídica",
    "open_ended": "Fundo aberto",
    "nav_frequency": "Frequência do valor da cota",
    "subscription_settlement_days": "Liquidação da aplicação (dias)",
    "redemption_notice_days": "Aviso de resgate (dias)",
    "redemption_settlement_days": "Liquidação do resgate (dias)",
    "management_fee_pct": "Taxa de gestão (%)",
    "performance_fee_pct": "Taxa de performance (%)",
    "high_water_mark": "Marca d'água",
    "benchmark_asset": "Ativo de referência",
    "distribution_policy": "Política de distribuição",
    "generic_type": "Tipo genérico",
    "raw_data": "Dados originais (JSON)",
    "normalization_status": "Situação da normalização",
    "normalization_notes": "Observações da normalização",
    "normalized_asset": "Ativo normalizado",
    "asset_class": "Classe",
    "asset_subclass": "Subclasse",
    "region": "Região",
    "liquidity_type": "Tipo de liquidez",
    "liquidity_days": "Liquidez (dias)",
    "classification_source": "Origem da classificação",
    "risk_factors": "Fatores de risco (JSON)",
    "price_date": "Data do preço",
    "price": "Preço",
    "price_type": "Tipo de preço",
    "event_type": "Tipo de evento",
    "event_date": "Data COM",
    "recognition_date": "Data de reconhecimento",
    "expected_settlement_date": "Liquidação esperada",
    "effective_settlement_date": "Liquidação efetiva",
    "settlement_date": "Data de liquidação (legado)",
    "percentage_rate": "Taxa percentual",
    "amount_paid": "Valor pago",
    "gross_amount_per_unit": "Valor bruto por unidade",
    "cum_price": "Preço COM",
    "factor": "Fator",
    "event_status": "Situação do evento",
    "version": "Versão",
    "supersedes": "Substitui o evento",
    "source": "Origem",
    "known_at": "Conhecido em",
    "change_reason": "Motivo da alteração",
    "canceled_at": "Cancelado em",
    "cancellation_reason": "Motivo do cancelamento",
}


@dataclass(frozen=True)
class RegistrationSpec:
    model: Any
    title: str
    columns: tuple[str, ...]
    search: tuple[str, ...]
    variant_field: str = ""
    variants: Any = field(default_factory=dict)
    detail_parent: str = ""
    parent_field: str = ""


class RegistrationForm(forms.ModelForm):  # type: ignore[type-arg]
    """Validações de cadastro além das constraints declaradas no model."""

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        model = self._meta.model
        if model is None:
            return data
        name = model.__name__
        for field_name, form_field in self.fields.items():
            if isinstance(form_field, forms.JSONField):
                data[field_name] = data.get(field_name) or {}
        if name == "DebtInstrument":
            if data.get("perpetual") and data.get("maturity_date"):
                self.add_error("maturity_date", "Dívida perpétua não possui vencimento.")
            if not data.get("perpetual") and not data.get("maturity_date"):
                self.add_error("maturity_date", "Informe o vencimento ou marque perpétuo.")
            if (
                data.get("issue_date")
                and data.get("maturity_date")
                and data["maturity_date"] <= data["issue_date"]
            ):
                self.add_error("maturity_date", "O vencimento deve ser posterior à emissão.")
        if name == "Fund":
            parent = data.get("parent_fund")
            visited = {self.instance.pk}
            while parent is not None:
                if parent.pk in visited:
                    self.add_error(
                        "parent_fund", "O vínculo de fundo pai não pode formar um ciclo."
                    )
                    break
                visited.add(parent.pk)
                parent = parent.parent_fund
        if name == "GenericAsset":
            data["raw_data"] = data.get("raw_data") or {}
            target = data.get("normalized_asset")
            if target and target.pk == self.instance.asset_id:
                self.add_error("normalized_asset", "Escolha outro ativo para normalização.")
        if (
            name == "AssetPrice"
            and data.get("price_type") == "CURVE"
            and data.get("asset")
            and data["asset"].asset_family != "DEBT"
        ):
            self.add_error("price_type", "Preço de curva é exclusivo de instrumentos de dívida.")
        if name == "AssetEvent":
            event_date = data.get("event_date")
            recognition_date = data.get("recognition_date")
            if event_date and recognition_date and recognition_date < event_date:
                self.add_error("recognition_date", "Reconhecimento não pode anteceder a Data COM.")
            for field_name in (
                "settlement_date",
                "expected_settlement_date",
                "effective_settlement_date",
            ):
                value = data.get(field_name)
                minimum = recognition_date or event_date
                if value and minimum and value < minimum:
                    self.add_error(
                        field_name,
                        "Liquidação não pode anteceder o reconhecimento ou a Data COM.",
                    )
            if (
                data.get("event_status") == AssetEvent.Status.SETTLED
                and not data.get("effective_settlement_date")
                and not data.get("settlement_date")
            ):
                self.add_error("effective_settlement_date", "Informe a data de liquidação efetiva.")
            if data.get("supersedes") and not data.get("change_reason"):
                self.add_error("change_reason", "Informe o motivo da nova versão.")
            canceled = data.get("event_status") == AssetEvent.Status.CANCELED
            if canceled and not data.get("canceled_at"):
                self.add_error("canceled_at", "Informe quando o evento foi cancelado.")
            if canceled and not data.get("cancellation_reason"):
                self.add_error("cancellation_reason", "Informe o motivo do cancelamento.")
        return data


def build_form(
    model: Any,
    *,
    data: Any = None,
    instance: Any = None,
    prefix: str = "main",
    exclude: Any = (),
) -> Any:
    excluded = ["created_at", "updated_at", "archived_at", *exclude]
    if model is AssetEvent:
        # Gerados pelo sistema: versão segue `supersedes` e conhecimento usa o instante da gravação.
        excluded.extend(["version", "known_at"])
    form_type = forms.modelform_factory(
        model,
        form=RegistrationForm,
        exclude=excluded,
        labels=LABELS,
    )
    form = form_type(data=data, instance=instance, prefix=prefix)
    for name, form_field in form.fields.items():
        form_field.widget.attrs["class"] = "in"
        if isinstance(form_field, forms.DateField):
            form_field.widget = forms.DateInput(
                format="%Y-%m-%d", attrs={"type": "date", "class": "in"}
            )
        if isinstance(form_field, forms.JSONField):
            form_field.widget.attrs["rows"] = 4
            form_field.required = not model._meta.get_field(name).blank
            form_field.help_text = 'Informe um objeto JSON válido, por exemplo: {"nota": "texto"}.'
        if isinstance(form_field.widget, forms.Textarea):
            form_field.widget.attrs["rows"] = 3
        if instance is not None and name == model._meta.pk.name:
            form_field.disabled = True
        if name in {"registration_number", "value"} and isinstance(form_field, forms.CharField):
            form_field.strip = False
    configure_references(form)
    return form


class IdentifierFormSet(BaseModelFormSet):  # type: ignore[type-arg]
    """Identificadores opcionais; valida duplicidade e principal por tipo."""

    registration_can_add: bool = False

    def add_fields(self, form: Any, index: Any) -> None:
        super().add_fields(form, index)
        for name, form_field in form.fields.items():
            form_field.widget.attrs["class"] = "in"
            if name == "value":
                form_field.strip = False
            if name == "DELETE":
                form_field.label = "Remover este identificador"

    def clean(self) -> None:
        super().clean()
        if any(self.errors):
            return
        primary_types: set[str] = set()
        for item in self.forms:
            values = item.cleaned_data
            if not values or values.get("DELETE") or not values.get("is_primary"):
                continue
            kind = values.get("identifier_type", "")
            if kind in primary_types:
                item.add_error("is_primary", "Já existe um identificador principal deste tipo.")
            primary_types.add(kind)


def identifier_formset(*, data: Any, instance: Any, rights: Any) -> Any:
    if not any(rights.values()):
        return None
    if data is not None and not any(name.startswith("identifiers-") for name in data):
        return None  # Clientes anteriores preservam os identificadores existentes.
    records = (
        AssetIdentifier.objects.filter(asset=instance)
        if instance
        else AssetIdentifier.objects.none()
    )
    factory = forms.modelformset_factory(
        AssetIdentifier,
        form=RegistrationForm,
        formset=IdentifierFormSet,
        fields=("identifier_type", "value", "is_primary"),
        labels=LABELS,
        extra=1 if rights.get("add") else 0,
        can_delete=bool(rights.get("delete")),
        max_num=100,
        validate_max=True,
    )
    result = cast(IdentifierFormSet, factory(data=data, queryset=records, prefix="identifiers"))
    result.registration_can_add = bool(rights.get("add"))
    for item in result.forms:
        id_field = item.fields["id"]
        if isinstance(id_field, forms.ModelChoiceField):
            id_field.queryset = records
        if not item.instance._state.adding and not rights.get("change"):
            for name, form_field in item.fields.items():
                if name not in {"id", "DELETE"}:
                    form_field.disabled = True
    return result


@dataclass
class RegistrationForms:
    resource: str
    spec: RegistrationSpec
    main: Any
    detail: Any = None
    identity: str = "new"
    identifiers: Any = None
    identifier_rights: Any = field(default_factory=dict)

    def is_valid(self) -> bool:
        main_valid = self.main.is_valid()
        detail_valid = self.detail.is_valid() if self.detail is not None else True
        if (
            self.detail is not None
            and self.spec.detail_parent == "asset"
            and self.detail._meta.model.__name__ == "CashAsset"
            and main_valid
        ):
            self.detail.instance.currency = self.main.cleaned_data["currency"]
        identifiers_valid = True
        if self.identifiers is not None:
            identifiers_valid = self.identifiers.is_valid()
            for item in self.identifiers.forms:
                if (
                    item.has_changed()
                    and item.instance._state.adding
                    and not self.identifier_rights.get("add")
                ):
                    item.add_error(None, "Você não tem permissão para adicionar identificadores.")
                    identifiers_valid = False
        return main_valid and detail_valid and identifiers_valid

    def add_detail_errors(self, error: ValidationError) -> None:
        for name, errors in getattr(error, "message_dict", {"__all__": error.messages}).items():
            for message in errors:
                self.detail.add_error(name if name in self.detail.fields else None, message)


def registration_forms(
    resource: str,
    *,
    data: Any = None,
    instance: Any = None,
    variant: str = "",
    identifier_rights: Any = None,
) -> RegistrationForms:
    spec = REGISTRY[resource]
    main = build_form(spec.model, data=data, instance=instance)
    detail = None
    if spec.variant_field:
        chosen = getattr(instance, spec.variant_field) if instance else variant
        if chosen not in spec.variants:
            chosen = next(iter(spec.variants))
        main.fields[spec.variant_field].initial = chosen
        main.fields[spec.variant_field].disabled = True
        detail_model, relation = spec.variants[chosen]
        detail_instance = None
        if instance is not None:
            with contextlib.suppress(ObjectDoesNotExist):
                detail_instance = getattr(instance, relation)
        excluded = [spec.detail_parent]
        if detail_model.__name__ == "CashAsset":
            excluded.append("currency")
        detail = build_form(
            detail_model, data=data, instance=detail_instance, prefix="detail", exclude=excluded
        )
        if instance is not None:
            setattr(detail.instance, spec.detail_parent, instance)
    bundle = RegistrationForms(
        resource, spec, main, detail, str(instance.pk) if instance is not None else "new"
    )
    if resource == "assets" and identifier_rights is not None:
        bundle.identifier_rights = identifier_rights
        bundle.identifiers = identifier_formset(
            data=data, instance=instance, rights=identifier_rights
        )
    return bundle


REGISTRY = {
    "assets": RegistrationSpec(
        Asset,
        "Ativos",
        ("name", "asset_family", "currency", "status"),
        ("name", "short_name", "identifiers__value", "listings__ticker"),
        "asset_family",
        {
            "EQUITY": (Equity, "equity_details"),
            "DEBT": (DebtInstrument, "debt_details"),
            "FUND": (Fund, "fund_details"),
            "CASH": (CashAsset, "cash_details"),
            "GENERIC": (GenericAsset, "generic_details"),
        },
        "asset",
    ),
    "venues": RegistrationSpec(
        TradingVenue, "Casas de negociação", ("code", "name", "country"), ("code", "name")
    ),
    "identifiers": RegistrationSpec(
        AssetIdentifier,
        "Identificadores",
        ("asset", "identifier_type", "value", "is_primary"),
        ("asset__name", "value"),
        parent_field="asset",
    ),
    "listings": RegistrationSpec(
        AssetListing,
        "Listagens",
        ("asset", "trading_venue", "ticker", "active"),
        ("asset__name", "ticker"),
        parent_field="asset",
    ),
    "classifications": RegistrationSpec(
        AssetClassification,
        "Classificações",
        ("asset", "asset_class", "liquidity_type"),
        ("asset__name", "asset_subclass"),
        parent_field="asset",
    ),
    "prices": RegistrationSpec(
        AssetPrice,
        "Preços",
        ("asset", "price_date", "price", "price_type"),
        ("asset__name",),
        parent_field="asset",
    ),
    "events": RegistrationSpec(
        AssetEvent,
        "Eventos de mercado",
        ("asset", "event_type", "event_date", "event_status"),
        ("asset__name",),
        parent_field="asset",
    ),
}


def configure_references(form: Any) -> None:
    for name, form_field in form.fields.items():
        if isinstance(form_field, forms.ModelChoiceField) and form_field.queryset is not None:
            target = form_field.queryset.model
            if target._meta.app_label == "entities":
                form_field.queryset = reference_queryset(target._meta.model_name)
                if target._meta.model_name == "entity":
                    form_field.queryset = form_field.queryset.filter(archived_at__isnull=True)
                    if name != "issuer_entity":
                        form_field.queryset = form_field.queryset.filter(entity_kind="COMPANY")
