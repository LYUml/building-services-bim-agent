"""Survey the usable lengths of a single facade. No equipment sizing or scoring here."""

import math
import numpy as np
import shapely as sh
from bsa.field import spaces
from . import window_heads


def at(anchor, along, out=0, side=0):
    x, y = anchor
    u, v = along
    return [x + v * out + u * side, y - u * out + v * side]


def rectangle(anchor, along, start, end, half):
    return sh.Polygon(
        [
            at(anchor, along, d, x)
            for d, x in [(start, half), (end, half), (end, -half), (start, -half)]
        ]
    )


def geo(elements, context=None):
    def union(pred):
        obj = sh.union_all([e["p"] for e in elements if pred(e)])
        sh.prepare(obj)
        return obj

    rows = [
        e
        for e in elements
        if e["kind"] in ("COLUMN", "WINDOW", "DOOR", "ENTRANCE_DOOR", "WALL_VOID")
    ]
    openings = sh.union_all([e["p"] for e in rows])
    sh.prepare(openings)
    return dict(
        wall=union(lambda e: e["kind"] == "WALL"),
        openings=openings,
        opening_rows=rows,
        facade_context=context,
        outer=union(
            lambda e: e["category"] in ("area", "separator", "opening")
            and e["kind"] not in ("VOID", "OUTDOOR_VOID")
        ),
        inside=union(lambda e: e["kind"] == "COLUMN"),
    )


def service_grid(project):
    """Refine the measured facade without removing an existing angle or station."""
    pitch = project.get("station_pitch_mm", 100)
    yaw = project.get("axis_step_deg", 15)
    if type(pitch) is not int or pitch < 20 or 100 % pitch:
        raise ValueError("Station pitch must divide 100 mm and be at least 20 mm")
    if type(yaw) is not int or yaw < 3 or 15 % yaw:
        raise ValueError("Axis step must divide 15 degrees and be at least 3 degrees")
    angles = [0]
    for a in range(yaw, 31, yaw):
        angles.extend((-a, a))
    return pitch, angles


def stations(length, pitch):
    # Preserve nominal coordinates even when floating point steps accumulate.
    for start in np.arange(0.42, length - 0.41, 0.10):
        yield float(start)
        for step in range(pitch, 100, pitch):
            value = float(start) + step / 1000
            if value < length - 0.41 - 1e-10:
                yield value


def piers(r, scene, b):
    """Architectural service grid, snapped to stations along each external wall."""
    project = b["split"]
    back = project["back_from_inner_face_m"]
    access = project["access_side_m"]
    reach = project["discharge_m"]
    pitch, angles = service_grid(project)
    openings = window_heads.screen(r, scene, project)
    sh.prepare(openings)
    result = []
    for e in r["edges"]:
        if not e["out"] or e["length"] < 0.85:
            continue
        a = e["a"]
        length = e["length"]
        along = [(y - x) / length for x, y in zip(a, e["b"])]
        for station in stations(length, pitch):
            base = at(a, along, 0, float(station))
            if openings.intersects(rectangle(base, along, -0.05, back, 0.445)):
                continue
            if not scene["wall"].covers(rectangle(base, along, 0.025, 0.085, 0.221)):
                continue
            # Only one exterior leaf may be traversed. Exclude deep reveals.
            cut = sh.LineString([base, at(base, along, back)]).intersection(
                scene["wall"]
            )
            if cut.geom_type != "LineString" or not 0.09 <= cut.length <= 0.52:
                continue
            for angle in angles:
                c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
                u, v = along
                axis = [u * c - v * s, u * s + v * c]
                if scene["outer"].intersects(
                    rectangle(
                        base, axis, back - 0.20, back + 0.373 + reach, 0.435 + access
                    )
                ):
                    continue
                if openings.intersects(rectangle(base, axis, -0.05, back, 0.22)):
                    continue
                if scene["outer"].intersects(
                    rectangle(
                        base,
                        axis,
                        project["air_break_m"],
                        project["air_break_m"] + 0.15,
                        0.21,
                    )
                ):
                    continue
                bay = dict(anchor=base, along=axis, angle=angle, wall_m=cut.length)
                if project.get("platforms_m"):
                    bay["setbacks_m"] = [
                        d
                        for d in project["platforms_m"]
                        if not scene["outer"].intersects(
                            rectangle(
                                base,
                                axis,
                                back - 0.20,
                                d + 0.373 + reach,
                                0.435 + access,
                            )
                        )
                        and not openings.intersects(
                            rectangle(base, axis, -0.05, d, 0.22)
                        )
                    ]
                    if not bay["setbacks_m"]:
                        continue
                result.append(bay)
    return result


def points(slot, depth, span, sense):
    c = at(slot["anchor"], slot["along"], -depth)
    return at(c, slot["along"], 0, sense * span / 2) + at(
        c, slot["along"], 0, -sense * span / 2
    )


def check_geometry(room, scene, slot, coords, width, depth):
    a = slot["anchor"]
    p = scene["route_boundary"] if "route_boundary" in scene else spaces.polygon(room)
    center = at(a, slot["along"], -depth)
    axis = sh.LineString([coords[:2], coords[2:]])
    clearance = max(0.51, width / 2)
    columns = scene["inside"]
    start = 0.15
    if passage := slot.get("transit"):
        start += passage["far_m"]
        if depth <= start:
            raise ValueError("Indoor unit outside served room")
    route = rectangle(a, slot["along"], -depth, -start, 0.22)
    if (
        # A faceted round cap is inscribed and can miss a shortfall at a corner.
        not p.covers(axis)
        or axis.distance(p.boundary) < clearance - 1e-9
        or (not columns.is_empty and axis.distance(columns) <= clearance)
        or not p.buffer(0.005).covers(route)
        or columns.intersects(route)
    ):
        raise ValueError("Ceiling access or service corridor blocked")
    if (
        math.dist(center, [(x + y) / 2 for x, y in zip(coords[:2], coords[2:])])
        > 0.0001
    ):
        raise ValueError("Indoor unit not aligned with penetration")


def bounds(rooms, els, b):
    scene = geo(els)
    return {r["key"]: piers(r, scene, b) for r in rooms}
