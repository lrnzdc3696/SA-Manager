import re
from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()


@register.simple_tag
def url_replace(request, **kwargs):
    """
    Rebuilds the current query string with the given keys replaced —
    used by sortable column headers so clicking "Name" keeps the existing
    search/filter/page params intact and only changes `sort`.
    Usage: <a href="?{% url_replace request sort='name_desc' %}">
    """
    query = request.GET.copy()
    for key, value in kwargs.items():
        query[key] = value
    if "page" not in kwargs:
        query.pop("page", None)  # changing sort/filter/search should reset pagination
    return query.urlencode()


@register.inclusion_tag("partials/pagination.html", takes_context=True)
def render_pagination(context, page_obj, ajax=True):
    """
    Reusable, windowed pagination control (1 ... 4 5 [6] 7 8 ... 42) used by
    every list page (patients, file-out, and future UA/X-ray lists). Preserves
    all current query params except `page`. `ajax=True` marks the links with
    class="ajax-link" so pages using the dynamic-search JS intercept clicks
    instead of doing a full page reload.
    """
    request = context["request"]
    total = page_obj.paginator.num_pages
    current = page_obj.number
    window = 2
    keep = {1, total}
    for p in range(current - window, current + window + 1):
        if 1 <= p <= total:
            keep.add(p)
    sorted_keep = sorted(keep)

    def build_url(p):
        qp = request.GET.copy()
        qp["page"] = p
        return f"?{qp.urlencode()}"

    items = []
    prev_page = None
    for p in sorted_keep:
        if prev_page is not None and p - prev_page > 1:
            items.append({"ellipsis": True})
        items.append({"number": p, "url": build_url(p), "is_current": p == current})
        prev_page = p

    prev_url = build_url(page_obj.previous_page_number()) if page_obj.has_previous() else None
    next_url = build_url(page_obj.next_page_number()) if page_obj.has_next() else None

    return {
        "page_obj": page_obj,
        "items": items,
        "prev_url": prev_url,
        "next_url": next_url,
        "ajax": ajax,
    }


@register.filter
def highlight(value, query):
    """
    Wraps the matched substring of `query` inside `value` with <mark>.
    Used on the patient list to visually confirm why a row matched a search
    (partial match on name or code).
    """
    if not query:
        return value
    text = str(value)
    pattern = re.compile(re.escape(str(query)), re.IGNORECASE)
    result = pattern.sub(lambda m: f"<mark>{escape(m.group(0))}</mark>", escape(text))
    return mark_safe(result)
