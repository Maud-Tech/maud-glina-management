from decimal import Decimal

from django import template

from maud.shared.formatting import number

register = template.Library()


@register.filter
def display_number(value: Decimal | int | None) -> str:
    return number(value)
