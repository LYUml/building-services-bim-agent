"""Space-only geometry projection in gbXML."""

from ...readback.footprints import polygon
from ...readback.room_projection import compare_spaces
from .profile import PROFILE, ROOT
from .reader import read
from .writer import write

__all__ = ["ROOT", "read", "write", "compare"]


def _measure(index, space, native):
    return polygon(space)[0], space.loops_m[0][0][2], space.height_m


def compare(source, reopened):
    if reopened.evidence.get("exchange_profile") != PROFILE:
        raise ValueError("gbXML exchange profile missing")
    return compare_spaces(source, reopened, measure=_measure, length_limit=1.0e-6, area_limit=1.0e-6)
