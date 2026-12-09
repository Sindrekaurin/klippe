from django import template

register = template.Library()


@register.filter
def kr(value):
    return f"{int(value):,}".replace(",", " ") + " kr"


@register.filter
def varighet(minutes):
    minutes = int(minutes)
    hours, rest = divmod(minutes, 60)
    if hours and rest:
        return f"{hours} t {rest} min"
    if hours:
        return f"{hours} t"
    return f"{rest} min"


@register.filter
def farge(pk):
    return int(pk) % 5


@register.filter
def fornavn(name):
    return (name or "").strip().split(" ")[0]
