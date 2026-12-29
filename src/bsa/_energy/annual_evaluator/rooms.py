"""Convert fully measured rectangular room observations to thermal boxes."""

from math import isclose

from ..readback.footprints import polygon
from ..readback.model import identifier, number

SCHEMA = "bsa.annual-rooms/1"


def _box(space, row, adapter):
    if space.height_m is None:
        raise ValueError("Uniform room height required for " + space.uid)
    shape, _ = polygon(space)
    if len(space.loops_m) != 1 or not shape.equals(shape.envelope):
        raise ValueError("Only axis-aligned rectangular rooms without voids are supported: " + space.uid)
    if space.area_m2 is not None and not isclose(shape.area, space.area_m2, rel_tol=1e-6, abs_tol=1e-6):
        raise ValueError("Recorded area differs from the measured floor for " + space.uid)
    x, y, x1, y1 = shape.bounds
    z = space.loops_m[0][0][2]
    # Remove only sub-nanometre conversion noise, below the thermal adjacency tolerance.
    return dict(
        id=row["id"],
        source=f"{row['source']} ({adapter}, {space.uid})",
        origin_m=[round(v, 9) for v in (x, y, z)],
        size_m=[round(v, 9) for v in (x1 - x, y1 - y, space.height_m)],
    )


def measure(observation, adapter, mapping):
    if (
        set(mapping) != {"schema", "source", "north_axis_deg", "frame", "spaces"}
        or mapping["schema"] != SCHEMA
        or observation.model.frame != mapping["frame"]
        or not 0 <= number(mapping["north_axis_deg"]) < 360
    ):
        raise ValueError("Explicit room mapping, matching frame and energy north axis required")
    identifier(mapping["source"], "room mapping source")
    rows = mapping["spaces"]
    spaces = {s.uid: s for s in observation.model.spaces}
    if (
        not isinstance(rows, list)
        or not 1 <= len(rows) <= 100
        or any(not isinstance(row, dict) or set(row) != {"uid", "id", "source"} for row in rows)
    ):
        raise ValueError("One to 100 sourced room mappings required")
    for row in rows:
        for field in row:
            identifier(row[field], "room " + field)
    if len(rows) != len(spaces) or {r["uid"] for r in rows} != spaces.keys():
        raise ValueError("Map every observed space exactly once")
    if observation.evidence.get("quantity_conflicts"):
        raise ValueError("Resolve model quantity conflicts before simulation")
    measured = [_box(spaces[row["uid"]], row, adapter) for row in rows]
    return measured, dict(
        adapter=adapter,
        frame=observation.model.frame,
        evidence=observation.evidence,
        complete_observed_space_coverage=True,
        ignored_service_elements=len(observation.model.elements),
        limitations=[*observation.limitations, "Only room geometry is taken from this observation."],
    )
