"""Check outward gross boundary loops and the actual host and winding of each window."""

from math import dist

from ....readback import Glazing, Model, glazing
from ....room_envelope import faces
from ..profile import coordinates, q
from .links import check, child, label
from .spec import ROLES


def _points(loop):
    check(loop, ("CartesianPoint",))
    for point in loop:
        check(point, ("Coordinate",))
        for coord in point:
            check(coord)
    return coordinates(loop, 1.0)


def _geometry(node):
    geom = check(child(node, "PlanarGeometry"), ("PolyLoop",), unit="Meters")
    return _points(child(geom, "PolyLoop"))


def same_loop(actual, expected):
    """Allow a different start corner. Reversing orientation reverses the exposure."""
    n = len(expected)
    if len(actual) != n or not any(
        all(dist(point, expected[(start + i) % n]) <= glazing.EPSILON for i, point in enumerate(actual))
        for start, corner in enumerate(expected)
        if dist(corner, actual[0]) <= glazing.EPSILON
    ):
        raise ValueError("Changed or reversed gbXML envelope geometry")


def measure(parent, shell, model, links):
    room = model.spaces[0]
    expected = list(faces(room))
    surfaces = {face.get("id"): face for face in parent.findall(q("Surface"))}
    if (
        len(shell) != len(expected)
        or len(surfaces) != len(expected)
        or len(surfaces) != len(parent.findall(q("Surface")))
    ):
        raise ValueError("Expected one gbXML Surface for each shell face")
    panes = {}
    for index, role, points in expected:
        ref = f"Surface-{index + 1}"
        if ref not in surfaces:
            raise ValueError("Missing gbXML envelope surface " + ref)
        face = check(
            surfaces[ref],
            ("AdjacentSpaceId", "PlanarGeometry", "Opening"),
            id=ref,
            surfaceType=ROLES[role],
            constructionIdRef="C-" + role,
            exposedToSun="false" if role == "floor" else "true",
        )
        check(child(face, "AdjacentSpaceId"), spaceIdRef="Space-1")
        same_loop(_geometry(face), points)
        same_loop(_points(shell[index]), points)
        for pane in face.findall(q("Opening")):
            uid = label(pane, "CADObjectId")
            if uid in panes:
                raise ValueError("Repeated gbXML pane UID")
            panes[uid] = (pane, index, _geometry(pane))
    windows = {}
    measured = []
    for number, uid in enumerate(sorted(panes), 1):
        pane, _, points = panes[uid]
        opening = pane.get("openingType")
        glass = f"Glass-{number}"
        check(
            pane,
            ("PlanarGeometry", "CADObjectId"),
            id=f"Opening-{number}",
            openingType=opening,
            coordinatesAbsolute="true",
            windowTypeIdRef=glass,
        )
        windows[uid] = links.window(glass, opening)
        measured.append(Glazing(uid=uid, **glazing.measure(points, model.spaces, space_uid=room.uid)))
    result = Model(frame=model.frame, spaces=model.spaces, elements=(), glazing=tuple(measured))
    for uid, location in glazing.locate(result).get(room.uid, {}).items():
        _, index, points = panes[uid]
        if index != location["face"]:
            raise ValueError("gbXML window placed on a different host wall")
        same_loop(points, location["polygon_m"])
    return result, windows
