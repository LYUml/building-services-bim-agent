"""Mechanical coordination sheets. Combine verified neutral data with an A3 register."""

from . import access, floor, passage, registers, supply
from .common import LAYERS as LAYERS
from .common import book as book


def compose(layout, view):
    drawer = {
        "index": registers.index,
        "floor": floor.draw,
        "supply": supply.draw,
        "runs": registers.runs,
        "passage": passage.draw,
        "access": access.draw,
    }[view.kind]
    return drawer(layout, view)
