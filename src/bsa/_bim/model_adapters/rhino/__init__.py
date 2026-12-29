"""OpenNURBS 3DM geometry. The optional rhino3dm runtime is loaded on first use."""

from .reader import read
from .writer import write

PRECISION = dict.fromkeys(("origin_m", "axis_m", "loops_m", "normal", "width_axis", "height_m"), 1e-8)
__all__ = ["PRECISION", "read", "write"]
