"""Screen a complete proposed sleeve and exterior working space against the survey.

Source footprints are vertical extrusions. This checks measured geometry, never
structural suitability, fire stopping, neighbouring property or unmodelled slabs.
"""

import math
from collections import Counter

import shapely as sh
from shapely.affinity import affine_transform

from bsa.spatial_review import bimcraft
from . import window_heads
from .geometry import rectangle

EPS = 1e-6
HALF = 0.215
BACK = -0.12
FRONT = 0.70
TITLE = "Facade access and proposed wall cuts"


def sleeve(slot):
    return rectangle(slot["anchor"], slot["along"], BACK, FRONT, HALF)


def sweep_face(slot):
    return rectangle(slot["anchor"], slot["along"], -0.20, FRONT + 0.15, HALF)


def reservation(slot, size, cfg):
    w, d, _ = size
    return rectangle(
        slot["anchor"],
        slot["along"],
        cfg["back_from_inner_face_m"] - 0.20,
        slot["setback_m"] + d + cfg["discharge_m"],
        w / 2 + cfg["access_side_m"],
    )


def chords(wall, slot):
    """Find extrema over the full sleeve. A midline check misses thin jambs.

    In local (run, side) coordinates, intersections are affine in side
    between successive polygon vertices. Check both one-sided limits, and
    reject holes, disconnected cuts and any second wall on the same ray.
    """
    x, y = slot["anchor"]
    u, v = slot["along"]
    local = affine_transform(wall, [v, -u, u, v, y * u - x * v, -x * u - y * v])
    cut = sh.intersection(
        local, sh.box(-0.20, -HALF, FRONT + 0.15, HALF), grid_size=1e-7
    )
    polygons = [p for p in sh.get_parts(cut) if p.area > 1e-10]
    if len(polygons) != 1 or polygons[0].interiors:
        raise ValueError("Disconnected or perforated sleeve host")
    shape = polygons[0]
    x0, y0, x1, y1 = shape.bounds
    if y0 > -HALF + EPS or y1 < HALF - EPS or x0 < BACK - EPS or x1 > FRONT + EPS:
        raise ValueError("Sleeve extends beyond the single wall or proposed cut")
    pts = list(shape.exterior.coords)
    sides = sorted(set(y for _, y in pts))
    spans = []
    for lo, hi in zip(sides, sides[1:]):
        crossings = []
        for (a, b), (c, d) in zip(pts, pts[1:]):
            if min(b, d) <= lo and hi <= max(b, d):
                crossings.append([a + (c - a) * (s - b) / (d - b) for s in (lo, hi)])
        if len(crossings) != 2:
            raise ValueError("Multiple wall layers across the sleeve")
        spans.extend(abs(a - b) for a, b in zip(*crossings, strict=True))
    cosine = math.cos(math.radians(slot["angle"]))
    if min(spans) * cosine < 0.09 - EPS or max(spans) * cosine > 0.52 + EPS:
        raise ValueError("Wall thickness outside surveyed pier limits across sleeve")
    return min(spans), max(spans)


class Survey:
    """Index every surveyed storey, including those without retrofit rooms."""

    def __init__(self, floors, context=None):
        self.floors = len(floors)
        self.context = context
        self.items = [
            e
            for group in floors.values()
            for e in group
            if e["category"] in ("area", "separator", "opening")
            and e["kind"] not in ("VOID", "OUTDOOR_VOID")
        ]
        if context:
            self.items.extend(
                dict(e, p=sh.from_wkt(e["wkt"]), floor=None, category="exclusion")
                for e in context["bodies"]
            )
        self.index = sh.STRtree([e["p"] for e in self.items])
        self.hosts = {e["id"]: e.get("guid") for e in self.items if e["kind"] == "WALL"}

    def axes(self, room, slots):
        """Only prune conflicts common to every drain fall and rack setback."""
        top = room["z"] + room["h"]
        retained, hits = [], Counter()
        for slot in slots:
            blockers = [
                (e["id"], e["kind"], e["guid"])
                for e in self.nearby(sweep_face(slot), top - 0.35, top - 0.115)
                if e["category"] == "exclusion"
            ]
            if blockers:
                hits.update(blockers)
            else:
                retained.append(slot)
        return retained, dict(
            before=len(slots),
            after=len(retained),
            blockers=[
                dict(id=i, kind=k, guid=g, axes=n)
                for (i, k, g), n in sorted(hits.items())
            ],
        )

    def heads(self, room, slot, cfg):
        """Recover the normal pier strip and angled sleeve directly from the source."""
        if window_heads.policy(cfg) is None:
            return []
        if not self.context or self.context["pending"]:
            raise ValueError("Missing IFC facade obstruction geometry")
        u, v = slot["along"]
        a = math.radians(slot["angle"])
        c, s = math.cos(a), math.sin(a)
        normal = [u * c + v * s, v * c - u * s]
        back = cfg["back_from_inner_face_m"]
        strip = rectangle(slot["anchor"], normal, -0.05, back, 0.445)
        sweep = rectangle(
            slot["anchor"], slot["along"], -0.20, max(back, FRONT + 0.15), 0.22
        )
        return [
            e
            for i in self.index.query(strip.union(sweep), predicate="intersects")
            if (e := self.items[i])["floor"] == room["floor"] and e["kind"] == "WINDOW"
        ]

    def max_depth(self, room, slot, cfg, edge):
        """Screen deep rails before ranking. The actual reopened end is checked again."""
        openings = self.heads(room, slot, cfg)
        if not openings:
            return math.inf
        highest = max(e["z"] + e["h"] for e in openings)
        fall = (
            room["z"]
            + room["h"]
            - 0.35
            - highest
            - cfg["window_head_study"]["min_gap_m"]
        )
        return (
            fall / cfg["drain_grade"]
            + edge
            - cfg["air_break_m"]
            - cfg.get("setout_tolerance_m", 0.0)
        )

    def nearby(self, profile, low, high):
        return [
            self.items[i]
            for i in self.index.query(profile, predicate="intersects")
            if self.items[i]["z"] < high
            and self.items[i]["z"] + self.items[i]["h"] > low
        ]

    def external(self, key, profile, low, high):
        parts = [bimcraft.Prism(key, "access", profile, low, high, True)]
        for e in self.nearby(profile, low, high):
            parts.append(
                bimcraft.Prism(
                    e["id"], e["kind"], e["p"], e["z"], e["z"] + e["h"], False
                )
            )
        hits = bimcraft.inspect(parts)["hits"]
        if hits:
            conflict = hits[0]["ids"][1]
            raise ValueError(f"Exterior reservation {key} intersects {conflict}")

    def wall(self, room, slot, bottom, top):
        # Inspect the complete physical cut, plus the outer face. No
        # multiple wall crossings through a deep reveal or an adjacent leaf.
        sweep = sweep_face(slot)
        solids = []
        heights = {bottom, top}
        for e in self.nearby(sweep, bottom, top):
            if e["category"] == "area":
                if (
                    e["floor"] != room["floor"]
                    and e["p"].intersection(sweep).area > 1e-9
                ):
                    raise ValueError("Sleeve enters another storey " + e["id"])
                continue
            if e["kind"] != "WALL" or e["floor"] != room["floor"]:
                raise ValueError("Obstruction across sleeve " + e["id"])
            low, high = max(bottom, e["z"]), min(top, e["z"] + e["h"])
            solids.append((low, high, e))
            heights.update((low, high))
        spans = []
        levels = sorted(heights)
        for lo, hi in zip(levels, levels[1:]):
            if hi - lo <= EPS:
                continue
            material = [e["p"] for a, b, e in solids if a <= lo and b >= hi]
            if not material:
                raise ValueError("No continuous wall at sleeve height " + room["key"])
            spans.extend(chords(sh.union_all(material, grid_size=1e-7), slot))
        return dict(
            host_ids=sorted(e["id"] for _, _, e in solids),
            shortest_m=min(spans),
            longest_m=max(spans),
            band_m=[bottom, top],
            storeys_checked=self.floors,
        )

    def check(self, room, slot, cfg, size, outdoor_z, drain_z, high):
        """Use the worst endpoint at the specified indoor set-out tolerance."""
        extra = cfg.get("setout_tolerance_m", 0.0) * cfg["drain_grade"]
        low = drain_z - extra
        self.external(
            "O" + room["key"][1:],
            reservation(slot, size, cfg),
            outdoor_z - size[2] / 2,
            outdoor_z + size[2] / 2,
        )
        self.external(
            "T" + room["key"][1:],
            rectangle(
                slot["anchor"],
                slot["along"],
                cfg["air_break_m"],
                cfg["air_break_m"] + 0.15,
                0.21,
            ),
            low - 0.08,
            drain_z + extra + 0.08,
        )
        wall = self.wall(room, slot, low - 0.06, high)
        if openings := self.heads(room, slot, cfg):
            window_heads.record(
                openings,
                room,
                self.context,
                cfg["window_head_study"],
                wall,
                {self.hosts[k] for k in wall["host_ids"]},
            )
        return wall

    def racks(self, room, slot, cfg, prod, backs):
        top = room["z"] + room["h"]
        size = [v / 1000 for v in prod["size_mm"]]
        z = top - cfg["condenser_drop_m"]
        try:
            self.wall(room, slot, top - 0.35, top - 0.115)
        except ValueError:
            return []
        allowed = []
        for back in backs:
            area = reservation(dict(slot, setback_m=back), size, cfg)
            try:
                self.external(
                    "O" + room["key"][1:], area, z - size[2] / 2, z + size[2] / 2
                )
            except ValueError:
                continue
            allowed.append(back)
        return allowed


def fields(key, data):
    wall = data["sleeve"]
    labels = ", ".join(wall["host_ids"])
    if len(labels) > 19:
        labels = str(len(wall["host_ids"])) + " in services.json"
    return [
        key,
        labels,
        str(wall["storeys_checked"]),
        *[f"{z:+.3f}" for z in wall["band_m"]],
        f"{wall['shortest_m'] * 1000:.0f}",
        f"{wall['longest_m'] * 1000:.0f}",
        f"{data['setback_m']:.3f}",
    ]


def verify_report(text, rooms):
    from . import transit

    body = " ".join(text.split())
    if TITLE not in body:
        raise ValueError("Missing facade checks")
    for key, data in rooms.items():
        if body.count(" ".join(" ".join(fields(key, data)).split())) != 1:
            raise ValueError("Facade report row " + key)
    for row in window_heads.rows(rooms):
        if window_heads.TITLE not in body or body.count(" ".join(row)) != 1:
            raise ValueError("Window head report row " + row[0])
    for row in transit.rows(rooms):
        if transit.TITLE not in body or body.count(" ".join(row)) != 1:
            raise ValueError("Internal opening report row " + row[0])


def verify_sheet(export, sheet, level, rooms):
    import ezdxf
    from . import transit

    x0, y0 = sheet["window"][:2]
    scale = sheet["scale"]
    texts = [
        (
            (e.dxf.insert.x - x0) / scale,
            (e.dxf.insert.y - y0) / scale,
            " ".join(e.dxf.text.split()),
        )
        for e in ezdxf.readfile(export).modelspace().query("TEXT")
    ]
    height = min(178.0, 406 / len(level["rooms"]))
    for i, room in enumerate(level["rooms"]):
        key = room["key"]
        tag = key[1:]
        data = rooms[key]
        expected = (
            f"PLAN / U{tag} to O{tag} / Setback {data['setback_m']:.3f} m"
            f" / Wall path max {data['sleeve']['longest_m'] * 1000:.0f} mm"
        )
        if [
            s
            for x, y, s in texts
            if abs(x - 240) < 0.05 and abs(y - (520 - height * i)) < 0.05
        ] != [expected]:
            raise ValueError("Reopened facade check " + key)
        if note := window_heads.note(key, data):
            matches = [
                s
                for x, y, s in texts
                if abs(x - 16) < 0.05 and abs(y - (536.5 - height * (i + 1))) < 0.05
            ]
            if matches != [note]:
                raise ValueError("Reopened window head note " + key)
        if note := transit.note(key, data):
            matches = [
                s
                for x, y, s in texts
                if abs(x - 240) < 0.05 and abs(y - (536.5 - height * (i + 1))) < 0.05
            ]
            if matches != [note]:
                raise ValueError("Reopened internal opening note " + key)


def verify_plot(file, level, rooms):
    """Check printed clear space, including the ink width of AutoCAD's font."""
    import pymupdf
    from . import transit

    with pymupdf.open(file) as pdf:
        if len(pdf) != 1:
            raise ValueError("Expected one service plot")
        spans = [
            (" ".join(s["text"].split()), s["bbox"])
            for block in pdf[0].get_text("dict")["blocks"]
            for line in block.get("lines", [])
            for s in line["spans"]
            if s["text"].strip()
        ]
    gaps = {}
    for room in level["rooms"]:
        key = room["key"]
        tag = key[1:]
        plans = [
            box for text, box in spans if text.startswith(f"PLAN / U{tag} to O{tag} /")
        ]
        terminal = rooms[key]["air"].get("terminal", "TMRA")
        labels = [box for text, box in spans if text == f"S{tag} {terminal}"]
        if len(plans) != 1 or len(labels) != 1:
            raise ValueError("Missing or duplicated service heading " + key)
        if note := window_heads.note(key, rooms[key]):
            if sum(note in " ".join(s.split()) for s, _ in spans) != 1:
                raise ValueError(
                    "Missing or duplicated printed window head note " + key
                )
        left, right = plans[0], labels[0]
        if note := transit.note(key, rooms[key]):
            if sum(note in text for text, _ in spans) != 1:
                raise ValueError(
                    "Missing or duplicated printed internal opening note " + key
                )
        gap = (right[0] - left[2]) * 25.4 / 72
        if gap < 2 or abs(left[1] - right[1]) > 1.0:
            raise ValueError("Service heading clearance " + key)
        gaps[key] = gap
    return gaps
