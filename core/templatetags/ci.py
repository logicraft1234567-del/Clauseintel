from django import template
register = template.Library()

@register.filter
def make_list_nums(s):
    return [int(x) for x in str(s).split()]

import json as _json
from datetime import date as _date
from django.utils.html import escape
from django.utils.safestring import mark_safe


@register.filter
def pdate(v):
    try:
        return _date.fromisoformat(str(v)[:10]).strftime("%-d %b %Y")
    except Exception:
        return v or "—"


@register.filter
def jl(v):
    try:
        return _json.loads(v)
    except Exception:
        return []


@register.filter
def hl(text, needle):
    t = escape(text or "")
    n = escape((needle or "").strip())
    if len(n) > 5 and n in t:
        t = t.replace(n, f'<mark class="hl" id="hit">{n}</mark>', 1)
    return mark_safe(t)


@register.filter
def pct(v):
    try:
        return f"{round(float(v) * 100)}%"
    except Exception:
        return ""


@register.filter
def kb(v):
    try:
        return f"{int(v) / 1024:.0f} KB"
    except Exception:
        return ""


@register.filter
def make_words(s):
    return str(s).split()
