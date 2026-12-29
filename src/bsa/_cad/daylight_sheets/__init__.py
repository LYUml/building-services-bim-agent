"""Linked illuminance plans and numerical review sheets. No engine or file access."""

from . import checks, plan
from .bands import LAYERS as LAYERS
from .common import Book as Book
from .common import Case as Case
from .common import View


def views(cases):
    pages = [View("01", "BASELINE DAYLIGHT", cases[0])]
    if len(cases) == 2:
        pages.extend(
            (View("02", "ALTERNATIVE DAYLIGHT", cases[1]), View("03", "ILLUMINANCE CHANGE", cases[1], True))
        )
    pages.append(View(f"{len(pages) + 1:02d}", "SAMPLING CHECKS"))
    return tuple(pages)


def compose(book, view):
    return plan.draw(book, view) if view.case else checks.draw(book, view)
