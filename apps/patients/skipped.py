"""Record codes between 1 and the latest code that no active patient has."""
from .models import Patient


def skipped_ranges():
    """[(first, last), ...] in order. Works from the gaps, so a huge code is cheap."""
    ranges, previous = [], 0
    for code in Patient.objects.filter(code__gt=0).order_by("code").values_list("code", flat=True):
        if code > previous + 1:
            ranges.append((previous + 1, code - 1))
        previous = max(previous, code)
    return ranges


def skipped_total(ranges):
    return sum(last - first + 1 for first, last in ranges)
