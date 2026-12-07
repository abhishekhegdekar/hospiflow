from django import template

register = template.Library()


@register.filter
def mask_phone(value):
    """98XXXXXX12: enough to confirm a caller without exposing the full number."""
    value = str(value or "")
    if len(value) < 6:
        return value
    return value[:2] + "X" * (len(value) - 4) + value[-2:]


@register.filter
def inr(value):
    """Format a number as Indian rupees with Indian digit grouping (12,34,567)."""
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return value
    negative = amount < 0
    whole, frac = f"{abs(amount):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    text = f"₹{whole}" if frac == "00" else f"₹{whole}.{frac}"
    return f"-{text}" if negative else text


STATUS_STYLES = {
    "WAITING": "warning",
    "IN_CONSULT": "info",
    "DONE": "success",
    "CANCELLED": "secondary",
    "ADMITTED": "primary",
    "DISCHARGED": "success",
    "AVAILABLE": "success",
    "OCCUPIED": "danger",
    "CLEANING": "warning",
}


@register.filter
def status_color(status):
    return STATUS_STYLES.get(status, "secondary")


@register.simple_tag(takes_context=True)
def query_with(context, **kwargs):
    """Keep current GET params (search, filters) when building pagination links."""
    params = context["request"].GET.copy()
    for key, value in kwargs.items():
        params[key] = value
    return params.urlencode()
