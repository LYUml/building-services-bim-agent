"""Editable WCS model exchange. Paper annotations are never taken as model evidence."""

from .reader import read
from .writer import write

PRECISION = dict.fromkeys(("origin_m", "axis_m", "loops_m", "normal", "width_axis", "height_m"), 1e-9)
__all__ = ["PRECISION", "read", "write"]
