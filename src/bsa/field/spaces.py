"""Metric floor geometry. Room identities must include storey when plans repeat."""

import csv
import math
from functools import lru_cache
from pathlib import Path
from collections import defaultdict

import shapely as sh
from shapely.geometry import Point
from shapely.ops import nearest_points

OUTDOOR = {"TERRACE", "BALCONY", "WINTERGARTEN", "OUTDOOR_VOID", "VOID", "LOGGIA"}
KEEP_OUT = {"SHAFT", "VOID", "ELEVATOR", "STAIRCASE", "COLUMN", "STAIRS", "WALL_VOID"}


def polygon(e):
    p = sh.from_wkt(e["wkt"])
    if (
        p.geom_type not in ("Polygon", "MultiPolygon")
        or p.is_empty
        or not p.is_valid
        or p.area < 1e-5
        or not all(map(math.isfinite, p.bounds))
    ):
        raise ValueError("Check source polygon " + e["id"])
    return p


def parse(model):
    floors = defaultdict(list)
    ids = set()
    for e in model["elements"]:
        if (
            e["id"] in ids
            or not math.isfinite(e["z"])
            or not math.isfinite(e["h"])
            or e["h"] <= 0
        ):
            raise ValueError("Invalid or duplicate element " + e["id"])
        ids.add(e["id"])
        floors[e["floor"]].append(dict(e, p=polygon(e)))
    return floors


def homes(elements):
    units = defaultdict(list)
    for e in elements:
        if (
            e["category"] == "area"
            and e["usage"] == "RESIDENTIAL"
            and e["unit"]
            and e["kind"] not in OUTDOOR | KEEP_OUT
        ):
            units[e["unit"]].append(e)
    return units


def frame(p):
    corners = list(p.minimum_rotated_rectangle.exterior.coords)
    a, b = max(zip(corners, corners[1:]), key=lambda ab: math.dist(*ab))
    length = math.dist(a, b)
    width = (
        math.dist(corners[0], corners[1]) * math.dist(corners[1], corners[2]) / length
    )
    return length, width, (b[0] - a[0]) / length, (b[1] - a[1]) / length


def signature(p):
    length, width, _, _ = frame(p)
    return tuple(round(x, 2) for x in (p.area, p.length, length, width))


def xy(q):
    return [round(q.x, 5), round(q.y, 5)]


def seed(p):
    return sh.Point(sh.maximum_inscribed_circle(p, tolerance=0.045).coords[0])


def endpoints(p, n, clearance, spacing, previous=()):
    # Farthest-point placement on the residual ceiling also works with holes.
    free = p
    result = []
    for q in previous:
        if p.contains(q):
            free = free.difference(q.buffer(spacing - clearance))
    for _ in range(n):
        if free.is_empty:
            break
        q = seed(free)
        if (
            not p.contains(q)
            or p.boundary.distance(q) < clearance
            or any(q.distance(x) < spacing for x in [*previous, *result])
        ):
            q = seed(p) if not result and not previous else None
            if q is None or q.distance(p.boundary) < clearance:
                break
        result.append(q)
        free = free.difference(q.buffer(spacing - clearance + 0.02))
    return result


@lru_cache(1)
def cases():
    rows = defaultdict(list)
    for name in ("rooms.csv", "screened.csv"):
        with Path(__file__).with_name(name).open(encoding="utf8") as fp:
            for r in csv.DictReader(fp):
                if r["x"]:
                    rows[r["kind"]].append(
                        (
                            r,
                            tuple(
                                float(r[k])
                                for k in ("area", "perimeter", "long", "short")
                            ),
                        )
                    )
    return rows


def locate(room, site, n, clearance, spacing):
    p = room["p"]
    sig = signature(p)
    pool = cases()[room["kind"]]

    # Retrieval can change the first seed only. All clearances are re-evaluated.
    def delta(t):
        return sum(abs(a / b - 1) for a, b in zip(t[1], sig))

    from heapq import nsmallest

    for r, s in nsmallest(
        8,
        ((r, s) for r, s in pool if r["site"] != site and s != sig),
        key=lambda t: delta(t) - (0.14 if t[0].get("scope") == "unit_checks" else 0),
    ):
        if delta((r, s)) > 0.4:
            continue
        x0, y0, x1, y1 = p.bounds
        q = Point(x0 + float(r["x"]) * (x1 - x0), y0 + float(r["y"]) * (y1 - y0))
        if not p.contains(q) or p.boundary.distance(q) < clearance:
            continue
        alt = [q] + endpoints(p, n - 1, clearance, spacing, [q])
        if len(alt) == n and min(x.distance(p.boundary) for x in alt) >= max(
            clearance, 0.22 * sig[3] / n
        ):
            return alt, (r.get("scope") or "geometry") + "/" + "/".join(
                r[k] for k in ("site", "building", "room")
            )
    return endpoints(p, n, clearance, spacing), None


def exposure(elements, rooms):
    # Shared edges through partitions are adiabatic. Sample the facade normal at
    # 0.2 m or finer, skipping the neighbouring indoor projection.
    indoor = [
        e for e in elements if e["category"] == "area" and e["kind"] not in OUTDOOR
    ]
    occupied = sh.union_all([e["p"] for e in indoor])
    sh.prepare(occupied)
    out = {e["id"]: dict(facade_m=0, windows=[]) for e in rooms}
    for e in rooms:
        length = 0
        for part in sh.get_parts(e["p"]):
            coords = list(sh.orient_polygons(part).exterior.coords)
            for a, b in zip(coords, coords[1:]):
                d = math.dist(a, b)
                if d < 1e-6:
                    continue
                n = math.ceil(d / 0.2)
                dx, dy = b[0] - a[0], b[1] - a[1]
                length += (
                    d
                    / n
                    * sum(
                        not sh.contains_xy(
                            occupied,
                            a[0] + dx * (i + 0.5) / n + 0.50 * dy / d,
                            a[1] + dy * (i + 0.5) / n - 0.50 * dx / d,
                        )
                        for i in range(n)
                    )
                )
        out[e["id"]]["facade_m"] = round(length, 4)
    for window in elements:
        if window["kind"] != "WINDOW":
            continue
        p = window["p"]
        c = p.centroid
        r = min(indoor, key=lambda r: (r["p"].distance(c), r["id"]))
        if r["id"] not in out or r["p"].distance(c) > 0.55:
            continue
        width, _, dx, dy = frame(p)
        inside = nearest_points(r["p"], c)[0]
        sign = 1 if (c.x - inside.x) * dy - (c.y - inside.y) * dx > 0 else -1
        out[r["id"]]["windows"].append(
            dict(
                id=window["id"],
                m2=round(width * window["h"], 4),
                east=round(sign * dy, 5),
                north=round(-sign * dx, 5),
            )
        )
    return out
