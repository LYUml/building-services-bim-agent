"""Read explicitly identified net glass from reloaded MoosasPy faces and parents."""

from math import dist, isclose

from ...readback import Glazing
from ...readback.model import number, point

TOLERANCE = 1.0e-6


def _within(vertices, wall):
    # A grid of matching areas cannot establish which wall a pane belongs to.
    if len(wall) != 4:
        raise ValueError("Expected a rectangular native wall")
    left, right, *_ = sorted(wall, key=lambda p: p[2])
    dx, dy = right[0] - left[0], right[1] - left[1]
    length = dist(left[:2], right[:2])
    if length <= TOLERANCE:
        raise ValueError("Degenerate native parent wall")
    for p in vertices:
        x, y = p[0] - left[0], p[1] - left[1]
        if abs(x * dy - y * dx) / length > TOLERANCE or not 0 < (x * dx + y * dy) / length < length:
            raise ValueError("MOOSAS glazing is outside its parent wall")


def read(rows, spaces, native):
    by_id = {r.uid: r for r in spaces}
    for key, row in sorted(rows.items()):
        if "measured" not in row:
            continue
        room = by_id[row["identity"]["uid"]]
        if len(row["measured"]) != row["glazing"]:
            raise ValueError("Unexpected native glazing count")
        parents = {}
        for record in row["measured"]:
            vertices = tuple(point(p) for p in record["vertices"])
            _within(vertices, tuple(point(p) for p in record["wall_vertices"]))
            pane = Glazing.measured(record["uid"], vertices, (room,))
            if not isclose(
                pane.area_m2, number(record["area_m2"], positive=True), abs_tol=TOLERANCE, rel_tol=0
            ):
                raise ValueError("Net glazing area differs in MOOSAS room " + key)
            parents[pane.uid] = record["wall"]
            yield pane
        native[room.uid]["glazing_parents"] = parents
