"""Apoio às telas dos módulos (ADR 0010): campos de formulário, quem opera e erro no campo.

A tela monta o comando e chama o handler da slice; erro de regra volta para o campo certo.
"""

from collections.abc import Iterable
from typing import Any

from django import forms
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest

from maud.shared.errors import DomainError

DATE_FORMAT = "%Y-%m-%d"  # o que o <input type="date"> manda


def text_input(**attrs: Any) -> forms.TextInput:
    return forms.TextInput(attrs={"class": "in", **attrs})


def number_input(**attrs: Any) -> forms.TextInput:
    return forms.TextInput(attrs={"class": "in", "inputmode": "decimal", **attrs})


def select_input() -> forms.Select:
    return forms.Select(attrs={"class": "in"})


def area_input(rows: int = 3) -> forms.Textarea:
    return forms.Textarea(attrs={"class": "in", "rows": rows})


def date_field(*, required: bool = False) -> forms.DateField:
    return forms.DateField(
        required=required,
        input_formats=[DATE_FORMAT],
        widget=forms.DateInput(attrs={"class": "in", "type": "date"}, format=DATE_FORMAT),
    )


def reason_field() -> forms.CharField:
    return forms.CharField(required=False, max_length=2000, widget=area_input(2))


def actor_id(request: HttpRequest) -> int:
    """Quem está operando (as telas exigem login antes de chegar aqui)."""
    if request.user.pk is None:
        raise PermissionDenied
    return int(request.user.pk)


def set_choices(form: forms.Form, name: str, choices: Iterable[tuple[str, str]]) -> None:
    field = form.fields[name]
    assert isinstance(field, forms.ChoiceField)
    field.choices = list(choices)


def add_domain_error(form: forms.Form, error: DomainError, field_by_code: dict[str, str]) -> None:
    """Põe a mensagem da regra no campo dela (ou no topo do formulário, se não for de um campo)."""
    form.add_error(field_by_code.get(error.code), error.message)
