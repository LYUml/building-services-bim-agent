"""Surveyed wall contacts and normal openings, expressed in world metres."""

import math

import shapely as sh
from shapely import affinity
from shapely.geometry.polygon import orient

from .interference import SectionConflict


def contacts(room, scene):
    """Intersect room edges with the surveyed full external wall faces."""
    exposed = {
        r["mark"]: r["wall"]
        for r in room["exposure"]["faces"]
        if r["role"] == "exposed" and r["opposite"] == "EXTERNAL"
    }
    lines = list(orient(room["p"]).exterior.coords)
    for w in sorted((w for w in scene if w["id"] in exposed), key=lambda v: v["id"]):
        if w["guid"] != exposed[w["id"]] or w["kind"] != "WALL":
            raise ValueError("Missing exposed wall reference")
        for a, b in zip(lines, lines[1:]):
            length = math.dist(a, b)
            if length < 1e-6:
                continue
            u, v = ((y - x) / length for x, y in zip(a, b))
            # The left side of an anticlockwise edge points into the room.
            cross = [(x - a[0]) * v - (y - a[1]) * u for x, y in w["p"].exterior.coords]
            if abs(min(cross)) > 1e-5 or max(cross) <= 1e-5:
                continue
            line = sh.LineString([a, b])
            for edge in sh.get_parts(line.intersection(w["p"].buffer(1e-6))):
                if edge.length > 1e-5:
                    yield w, edge, math.atan2(v, u), max(cross)


def partition(room, wall):
    return any(
        face["mark"] == wall.get("id")
        and face["wall"] == wall["guid"]
        and face["role"] == "partition"
        and face["opposite"] == "INTERNAL"
        for face in room["exposure"]["faces"]
    )


def cut(tag, r, wall, policy):
    """Accept a complete normal crossing with jambs, never a grazing duct."""
    a, b = r["start"], r["end"]
    axis = 0 if abs(b[0] - a[0]) > abs(b[1] - a[1]) else 1
    span = math.dist(a[:2], b[:2])
    if abs(a[2] - b[2]) > 1e-7 or span < 1e-6:
        raise SectionConflict("Inspect oblique or vertical wall clash " + tag, tag)
    # A normal crossing need not line up with the survey axes. Use the
    # duct's own frame for the same full-depth jamb and end checks.
    if abs(a[1 - axis] - b[1 - axis]) > 1e-7:
        u, v = ((j - i) / span for i, j in zip(a[:2], b[:2]))
        angle = math.atan2(v, u)
        local = affinity.rotate(wall["p"], -angle, origin=a[:2], use_radians=True)
        level_run = dict(r, end=[a[0] + span, a[1], a[2]])
        result = cut(tag, level_run, dict(wall, p=local), policy)
        d = result["centre_m"][0] - a[0]
        del result["axis"]
        result.update(centre_m=[a[0] + d * u, a[1] + d * v, a[2]], along=[-v, u])
        return result
    x, y, z = a
    half = r["mm"] / 2000 + policy["opening_margin_m"]
    limits = wall["p"].bounds
    left, right = limits[axis], limits[axis + 2]
    start, end = sorted((a[axis], b[axis]))
    centre = list(a)
    centre[axis] = (left + right) / 2
    jamb = half + 0.01
    box = sh.box(left, y - jamb, right, y + jamb) if axis == 0 else sh.box(x - jamb, left, x + jamb, right)
    if not (
        start + 0.02 < left < right < end - 0.02
        and wall["p"].buffer(1e-5).covers(box)
        and wall["z"] + 0.01 <= z - half + 1e-6
        and z + half + max(0.01, policy["opening_head_m"]) <= wall["z"] + wall["h"] + 1e-6
    ):
        raise SectionConflict("Check opening extent " + tag + " / " + wall["id"], tag)
    return dict(
        wall=wall["id"],
        guid=wall["guid"],
        duct=tag,
        axis=axis,
        centre_m=centre,
        opening_m=half * 2,
        depth_m=right - left,
        approval="required",
    )


def cut_outline(cut, trim=0):
    """World footprint of the proposed square wall opening in metres."""
    x, y, _ = cut["centre_m"]
    half = cut["opening_m"] / 2 - trim
    t = cut["depth_m"] / 2
    if half <= 0 or t <= 0:
        raise ValueError("Opening is smaller than the context allowance")
    if "along" in cut:
        u, v = cut["along"]
        return sh.Polygon(
            [
                (x + a * v + b * u, y - a * u + b * v)
                for a, b in ((-t, -half), (t, -half), (t, half), (-t, half))
            ]
        )
    if cut.get("axis", 0) == 1:
        return sh.box(x - half, y - t, x + half, y + t)
    return sh.box(x - t, y - half, x + t, y + half)
