"""Grade measured room envelopes against independently reloaded MOOSAS geometry."""

import hashlib

from ...readback.locations import locate_terminals
from .rooms import AREA_LIMIT, LENGTH_LIMIT, polygon, source_room


def compare(source, reopened):
    from ...storey_rooms import envelope

    observed = {s.uid: s for s in reopened.model.spaces}
    if observed.keys() != {s.uid for s in source.spaces}:
        raise ValueError("Missing or additional space in MOOSAS bundle")
    metrics = []
    differences = []
    footprints = {}
    for i, space in enumerate(sorted(source.spaces, key=lambda s: s.uid), 1):
        result = observed[space.uid]
        native = reopened.native[space.uid]
        expected, data, z, height = envelope(source_room(i, space))
        if (
            hashlib.sha256(data).hexdigest() != native["files"]["surfaces.geo"]
            or native["source_area_m2"] != space.area_m2
            or (space.number, space.name) != (result.number, result.name)
        ):
            raise ValueError("Changed MOOSAS source boundary or room identity")
        shape = polygon(result)
        floor = result.loops_m[0][0][2]
        footprints[space.uid] = (shape, floor, result.height_m)
        row = dict(
            uid=space.uid,
            area_m2=shape.area,
            volume_m3=shape.area * result.height_m,
            holes=len(shape.interiors),
            height_error_m=abs(result.height_m - height),
            floor_error_m=abs(floor - z),
            boundary_error_m=shape.boundary.hausdorff_distance(expected.boundary),
            footprint_difference_m2=shape.symmetric_difference(expected).area,
        )
        if (
            len(expected.interiors) != row["holes"]
            or row["footprint_difference_m2"] > AREA_LIMIT
            or max(row["height_error_m"], row["floor_error_m"], row["boundary_error_m"]) > LENGTH_LIMIT
        ):
            differences.append(row)
        metrics.append(row)
    return dict(
        status="changed" if differences else "spaces_only",
        differences=differences,
        rooms=metrics,
        limits=dict(length_m=LENGTH_LIMIT, area_m2=AREA_LIMIT),
        omitted=dict(elements=len(source.elements), ports=sum(len(e.ports) for e in source.elements)),
        terminal_locations=locate_terminals(source, footprints, boundary_m=LENGTH_LIMIT),
        simulation_executed=False,
        design_accepted=False,
    )
