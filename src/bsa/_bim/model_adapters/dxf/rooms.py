"""Closed, horizontal, straight-edged CAD room rings with explicit units."""

from ...readback import Model, Space
from ...source_refs import file_hash
from ..base import Observation


def ring(entity, scale):
    if (
        entity.dxftype() != "LWPOLYLINE"
        or not entity.closed
        or entity.has_arc
        or entity.has_width
        or tuple(entity.dxf.extrusion) != (0.0, 0.0, 1.0)
    ):
        raise ValueError("Expected a closed linear +Z room polyline without segment widths")
    coords = tuple(tuple(v * scale for v in p) for p in entity.vertices_in_wcs())
    height = entity.dxf.thickness * scale
    if height < 0:
        raise ValueError("Negative DXF space extrusion")
    return coords, height or None


def room(uid, rows, scale, native):
    ordered = sorted(rows, key=lambda pair: pair[1]["ring"])
    loops = []
    source = None
    for i, (entity, data) in enumerate(ordered):
        if data.pop("ring") != i:
            raise ValueError("Duplicate or missing DXF room ring")
        points, height = ring(entity, scale)
        signature = (data, height, points[0][2])
        if source is None:
            source = signature
        elif source != signature:
            raise ValueError("Room rings disagree on attributes, elevation or height")
        loops.append(points)
    native[uid] = dict(rings=[e.dxf.handle for e, _ in ordered])
    return Space(
        uid=uid, loops_m=tuple(loops), height_m=source[1], number=source[0].pop("number", None), **source[0]
    )


def external(source, layout, frame, scale):
    """A named room layer is the sole untagged intake. Reject nested or overlapping outlines."""
    from shapely import STRtree
    from shapely.geometry import Polygon

    spaces = []
    native = {}
    footprints = []
    for entity in layout:
        if entity.dxf.layer.upper() != "A-ROOM" or entity.dxftype() != "LWPOLYLINE":
            continue
        coords, height = ring(entity, scale)
        uid = "dxf-" + entity.dxf.handle
        shape = Polygon([p[:2] for p in coords])
        if not shape.is_valid or shape.area <= 0:
            raise ValueError("Invalid room footprint: " + uid)
        native[uid] = dict(rings=[entity.dxf.handle], geometric_area_m2=shape.area)
        footprints.append(shape)
        spaces.append(Space(uid=uid, number=None, loops_m=(coords,), height_m=height))
    if not spaces:
        raise ValueError("Expected BSA exchange data or closed linear room polylines on A-ROOM")
    tree = STRtree(footprints)
    for i, shape in enumerate(footprints):
        for j in tree.query(shape, predicate="intersects"):
            if (
                j > i
                and spaces[j].loops_m[0][0][2] == spaces[i].loops_m[0][0][2]
                and shape.intersection(footprints[j]).area > 0
            ):
                raise ValueError(
                    "Overlapping or nested A-ROOM outlines require explicit room and void identities"
                )
    return Observation(
        Model(frame=frame, elements=(), spaces=tuple(spaces)),
        dict(
            source_sha256=file_hash(source), length_scale_m=scale, ignored_entities=len(layout) - len(spaces)
        ),
        native,
        (
            "External DXF. Only closed linear A-ROOM polylines in model space are read. Positive thickness supplies the extrusion height. No network or room identity is inferred from annotations.",
        ),
    )
