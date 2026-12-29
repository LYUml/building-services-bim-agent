"""Optional air and space schedule pages using the same paper template as the plan."""

from . import locator
from .index import prepare

# A table takes 15 mm for headings and at least 7 mm per record.
CAPACITY = 36
HEADING = 2


def paginate(counts):
    """Never split a small table just to fill a preceding page."""
    pages = []
    available = 0
    for key in ("inlets", "equipment", "terminals", "rooms", "branches"):
        total = counts.get(key, 0)
        start = 0
        while start < total:
            remaining = total - start
            if (
                available < HEADING + min(remaining, 3)
                or remaining + HEADING <= CAPACITY
                and available < remaining + HEADING
            ):
                pages.append([])
                available = CAPACITY
            take = min(remaining, available - HEADING)
            if 0 < remaining - take < 3 and take >= 6:
                take -= 3 - (remaining - take)
            pages[-1].append(dict(key=key, start=start, count=take))
            available -= HEADING + take
            start += take
    return pages


def index_plan(sheet, model, schedule, assessment):
    counts = prepare(model, sheet.frame, schedule, assessment)
    pages = paginate(counts)
    if pages:
        locator.draw(sheet)
    schedule["sheets"] = dict(
        counts=counts,
        pages=pages,
        zones="Letters go from left to right and row numbers from top to bottom on the plan. Inlet, insertion and interior room points only.",
    )
    return 1 + len(pages)
