"""Download names for reports, from the templates on the General settings page."""
import re

PLACEHOLDERS = ("date", "surnames", "codes", "count")
MAX_SURNAMES = 4


def unknown_placeholders(template):
    return [p for p in re.findall(r"\{[^{}]*\}", template) if p[1:-1] not in PLACEHOLDERS]


def _unique(items):
    return list(dict.fromkeys(item for item in items if item))


def build_name(template, dates, names, codes=(), fallback="report"):
    """File name without extension, safe on Windows, Mac and Linux."""
    dates = sorted(d for d in dates if d)
    date = ""
    if dates:
        date = dates[0].isoformat()  # year first, so files sort by date
        if dates[-1] != dates[0]:
            date += f" to {dates[-1].isoformat()}"
    surnames = _unique((n or "").split(",")[0].strip() for n in names)
    if len(surnames) > MAX_SURNAMES:
        surnames = surnames[:MAX_SURNAMES] + [f"and {len(surnames) - MAX_SURNAMES} more"]
    values = {
        "date": date,
        "surnames": " ".join(surnames),
        "codes": " ".join(_unique(str(c) for c in codes if c is not None)),
        "count": str(len(names)),
    }
    result = template or "{date} {surnames}"
    for key, value in values.items():
        result = result.replace("{" + key + "}", value)
    result = re.sub(r"[^\w .\-]", "", result)
    result = re.sub(r"\s+", " ", result).strip(" ._-")
    return result[:150].strip() or fallback
