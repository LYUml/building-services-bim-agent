"""3DM space extrusions with inner rings and optionally heightless planar rooms."""

from math import dist

from ...readback import Space
from ...readback.footprints import polygon
from .attributes import ROOM, coords, tag, vertices
from .geometry import LIMIT, curve, plane, validate_solid


def write(r, doc, attributes, space, part=None):
    shape, order = polygon(space)
    z = space.loops_m[0][0][2]
    rings = [space.loops_m[i] for i in order]
    outline = curve(r, rings[0], close=True)
    if space.height_m is None:
        if len(rings) != 1:
            raise ValueError("3DM rooms with shafts require a measured height")
        data = tag(attributes, "outline", space, ROOM, uid=space.uid, repeated=rings[0][0] == rings[0][-1])
        return doc.Objects.AddCurve(outline, data)
    body = r.Extrusion.CreateWithPlane(
        outline, plane(r, (0, 0, z), (1, 0, 0), (0, 1, 0)), space.height_m, True
    )
    if not body:
        raise ValueError("Could not extrude room profile")
    for ring in rings[1:]:
        opening = curve(r, [(x, y, 0) for x, y, _ in ring], close=True)
        if not body.AddInnerProfile(opening):
            raise ValueError("Could not add Rhino room opening")
    validate_solid(r, body)
    # OpenNURBS normalizes outer and inner orientation. Keep order without storing coordinates twice.
    flags = [(i == 0) != boundary.is_ccw for i, boundary in enumerate([shape.exterior, *shape.interiors])]
    data = tag(
        attributes,
        "architecture" if part else "room",
        space,
        ROOM,
        uid=space.uid,
        order=order,
        **(dict(source_uid=part.source_uid, part_kind=part.kind) if part else {}),
        reversed=flags,
        repeated=[ring[0] == ring[-1] for ring in rings],
    )
    return doc.Objects.AddExtrusion(body, data)


def _rings(r, body, scale):
    validate_solid(r, body)
    a, b = coords(body.PathStart, scale), coords(body.PathEnd, scale)
    if dist(a[:2], b[:2]) > LIMIT or abs(a[2] - b[2]) <= LIMIT:
        raise ValueError("Rhino room must have a vertical sweep")
    floor = 0.0 if a[2] < b[2] else 1.0
    loops = tuple(vertices(body.Profile3d(i, floor), scale, closed=True) for i in range(body.ProfileCount))
    if not loops or any(abs(p[2] - min(a[2], b[2])) > LIMIT for loop in loops for p in loop):
        raise ValueError("Invalid 3DM floor elevation")
    return loops, abs(a[2] - b[2])


def _restore(loops, metadata):
    order = metadata.pop("order")
    rev = metadata.pop("reversed")
    repeated = metadata.pop("repeated")
    if (
        any(type(k) is not int for k in order)
        or sorted(order) != list(range(len(loops)))
        or any(type(v) is not bool for v in [*rev, *repeated])
    ):
        raise ValueError("Invalid 3DM room ring order")
    result = [None] * len(loops)
    for ring, key, reverse, close in zip(loops, order, rev, repeated, strict=True):
        if reverse:
            ring = ring[:1] + ring[:0:-1]
        result[key] = ring + ring[:1] if close else ring
    return tuple(result)


def read(r, geometry, uid, scale, *, kind=None, data=None):
    info = {} if data is None else dict(data)
    if kind == "room" or (kind is None and isinstance(geometry, r.Extrusion)):
        loops, height = _rings(r, geometry, scale)
        if data is not None:
            loops = _restore(loops, info)
    else:
        loop = vertices(geometry, scale, closed=True)
        if info.pop("repeated", False):
            loop += loop[:1]
        loops, height = (loop,), None
    room = Space(uid=uid, loops_m=loops, height_m=height, number=info.pop("number", None), **info)
    shape, _ = polygon(room)
    return room, shape
