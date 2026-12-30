"""Bind measured rooms to the same routing problem regardless of the host."""

from bsa.model_adapters import read_model
from bsa.readback import envelopes, footprints
from bsa.readback.model import identifier
from shapely import Polygon

from .brief import fields
from .geometry import Part

KINDS = dict(
    wall="WALL",
    column="COLUMN",
    door_opening="DOOR",
    window_opening="WINDOW",
    railing="RAILING",
    stair_zone="STAIRS",
    obstacle="OBSTACLE",
)


def profile(item, kind):
    shape, _ = footprints.polygon(item)
    return Part(item.uid, kind, shape, item.loops_m[0][0][2], item.height_m)


def _equipment(items):
    for item in items:
        if not item.box or item.origin_m is None:
            raise ValueError("Need a measured obstacle envelope for existing element " + item.uid)
        points = envelopes.corners(item)
        if not points or any(abs(z - points[0][2]) > 1e-7 for x, y, z in points):
            raise ValueError("Expected an upright coordination box " + item.uid)
        yield Part(
            item.uid,
            item.role.upper(),
            Polygon([(x, y) for x, y, z in points]),
            points[0][2],
            item.box.size_m[2],
        )


def read(path, settings):
    fields(settings, "adapter sha256 frame kinds_by_uid")
    adapter = settings["adapter"]
    frame = identifier(settings["frame"], "model frame")
    observation = read_model(adapter, path, frame=frame)
    saved = observation.model
    kinds = settings["kinds_by_uid"]
    if not isinstance(kinds, dict) or not kinds or not set(kinds) <= {s.uid for s in saved.spaces}:
        raise ValueError("Bind service and transit spaces by observed identity")
    rooms = []
    obstacles = []
    for item in saved.spaces:
        if item.uid in kinds:
            rooms.append(profile(item, kinds[item.uid]))
        else:
            obstacles.append(profile(item, "OTHER_SPACE"))
    obstacles.extend(profile(p, KINDS[p.kind]) for p in saved.architecture)
    details = {}
    if adapter == "ifc":
        from bsa.model_adapters.ifc.barriers import measure

        products, details = measure(path, observation)
        obstacles.extend(Part(*item) for item in products)
    else:
        obstacles.extend(_equipment(saved.elements))
    context = dict(
        frame=frame,
        source=adapter,
        readback_limitations=list(observation.limitations),
        height_basis="Saved space solids. Clear ceiling and concealed services need separate site evidence.",
        space_names={s.uid: s.number or s.name for s in saved.spaces},
        **details,
    )
    return rooms, obstacles, context
