"""IFC2X3/IFC4 reader and IFC4 engineering projection writer. SDK imported on demand."""

from .reader import read
from .writer import write

PRECISION = dict.fromkeys(
    (
        "origin_m",
        "axis_m",
        "loops_m",
        "normal",
        "width_axis",
        "height_m",
        "size_m",
        "length_m",
        "area_m2",
        "flow_l_s",
        "assigned_l_s",
    ),
    1e-8,
)
__all__ = ["PRECISION", "read", "write"]
