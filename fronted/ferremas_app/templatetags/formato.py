from django import template

register = template.Library()


@register.filter
def miles(valor):
    """159940 → "159.940", como se escriben los montos en Chile."""
    try:
        return f'{int(valor):,}'.replace(',', '.')
    except (TypeError, ValueError):
        return valor
