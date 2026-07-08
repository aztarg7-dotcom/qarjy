from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def money(value):
    if value in (None, ""):
        return "0"

    try:
        amount = Decimal(str(value)).quantize(Decimal("1"))
    except (InvalidOperation, ValueError):
        return value

    sign = "-" if amount < 0 else ""
    digits = str(abs(int(amount)))
    groups = []
    while digits:
        groups.append(digits[-3:])
        digits = digits[:-3]

    return sign + " ".join(reversed(groups))
