"""Grade measured room envelopes against independently reloaded MOOSAS geometry."""

import hashlib

from ...readback.room_projection import compare_spaces
from .rooms import AREA_LIMIT, LENGTH_LIMIT, source_room


def _measure(index, space, native):
    from ...storey_rooms import envelope

    expected, data, z, height = envelope(source_room(index, space))
    if (
        hashlib.sha256(data).hexdigest() != native["files"]["surfaces.geo"]
        or native["source_area_m2"] != space.area_m2
    ):
        raise ValueError("Changed MOOSAS source boundary or area")
    return expected, z, height


def compare(source, reopened):
    return compare_spaces(
        source, reopened, measure=_measure, length_limit=LENGTH_LIMIT, area_limit=AREA_LIMIT
    )
