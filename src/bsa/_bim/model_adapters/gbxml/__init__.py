"""Room shell projection and optional declared envelope in gbXML."""

from ...readback.room_projection import compare_spaces
from .envelope import OPTIONS
from .profile import PROFILE, ROOT, measure
from .reader import read
from .writer import write

__all__ = ["ROOT", "read", "write", "compare", "OPTIONS"]


def compare(source, reopened):
    if reopened.evidence.get("exchange_profile") != PROFILE:
        raise ValueError("gbXML exchange profile missing")
    return compare_spaces(source, reopened, measure=measure, length_limit=1.0e-6, area_limit=1.0e-6)
