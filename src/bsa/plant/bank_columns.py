"""Check paired terminal locations and ceiling throw against surveyed columns."""

from functools import lru_cache

import numpy as np
import shapely as sh

from bsa.field import spaces
from bsa import air_coverage
from bsa.split_system.terminal_catalogue import BOX_M
from .bank_branches import terminal


def screen(room, scene, air):
    """Only expand the search where the air distribution band intersects columns."""
    p = spaces.polygon(room)
    top = room["z"] + room["h"]
    columns = [
        o
        for o in scene
        if o["kind"] == "COLUMN"
        and o["p"].intersects(p)
        and o["z"] < top
        and o["z"] + o["h"] > room["z"] + air["free_m"]
    ]
    return Screening(room, p, columns, air) if columns else None


class Screening:
    def __init__(self, room, p, columns, air):
        self.columns = sorted(o["id"] for o in columns)
        self.obstacles = sh.union_all([o["p"] for o in columns])
        self.gap = max(air["clearance_m"], air["opening_margin_m"])
        self.y0 = p.bounds[1] + 0.52
        self.y1 = p.bounds[3] - 0.52
        clear = p.difference(self.obstacles)
        if clear.is_empty:
            raise ValueError("No throw area after column survey " + room["key"])
        # Exclude the footprint of a full-height column only. Points under a
        # partial overhead obstruction still count against the coverage target.
        full = sh.union_all(
            [
                o["p"]
                for o in columns
                if o["z"] <= room["z"] + 1e-6
                and o["z"] + o["h"] >= room["z"] + room["h"] - 1e-6
            ]
        )
        points = air_coverage.throw_grid(p)
        self.points = points[~sh.intersects_xy(full, *points.T)]
        if not len(self.points):
            raise ValueError("No occupied grid after column survey " + room["key"])
        # The visible grid must retain the room's original 120 mm lattice.
        sight = air_coverage.SightGrid(clear, points=self.points)

        @lru_cache(maxsize=96)
        def distance(x, y):
            visible = sight.visible(x, y)
            return np.where(
                visible, np.hypot(self.points[:, 0] - x, self.points[:, 1] - y), np.inf
            )

        self.distance = distance
        self.removed_m2 = p.intersection(full).area

    def nearest(self, outlets):
        return np.min([self.distance(*pt) for pt in outlets], axis=0)

    def clearance(self, outlets, extracts, module_mm, bore_mm):
        """Conservative plan check. The final system also gets a 3D clearance check."""
        shapes = []
        for centres, main, face in (
            (outlets, self.y0, max(BOX_M[0], module_mm / 1000)),
            (extracts, self.y1, BOX_M[0]),
        ):
            for x, y in centres:
                r = face / 2
                shapes.append(sh.box(x - r, y - r, x + r, y + r))
                shapes.append(sh.box(x - 0.23, main - 0.23, x + 0.23, main + 0.23))
                radius = bore_mm / 2000
                shapes.append(
                    sh.box(x - radius, min(y, main), x + radius, max(y, main))
                )
        return float(np.min(sh.distance(shapes, self.obstacles)))

    def record(self, original, module_mm, rejected, comparisons):
        result = dict(
            columns=self.columns,
            grid_points=len(self.points),
            footprint_m2=self.removed_m2,
            minimum_gap_m=self.gap,
            rejected=dict(rejected),
            comparisons=comparisons,
            projection="Obstacles crossing the service band block direct horizontal throw. Full-height footprints leave the grid. Room load areas retained.",
        )
        if original is None:
            return dict(
                result,
                original=None,
                reason="No qualifying unobstructed starting layout",
            )
        t = original["terminal"]
        gap = self.clearance(
            original["supply"], original["extract"], module_mm, t["mm"]
        )
        fraction = float(np.mean(self.nearest(original["supply"]) <= t["throw_m"]))
        result["original"] = dict(
            supply=original["supply"],
            extract=original["extract"],
            model=t["model"],
            flow_lps=original["flow_lps"],
            count=original["count"],
            coverage=original["coverage"],
            visible=fraction,
            gap_m=gap,
        )
        return result


def confirm(model, air, bank, items, brief):
    """Repeat the visibility and range checks with native terminal points and duties."""
    rows = bank["rooms"]
    if not any("column_check" in r for r in rows.values()):
        return
    zones = {r["key"]: r for r in model["zones"]}
    scene = spaces.parse(model)
    for k, r in rows.items():
        if "column_check" not in r:
            continue
        room = zones[k]
        survey = screen(room, scene[room["floor"]], air)
        if survey is None or survey.columns != r["column_check"]["columns"]:
            raise ValueError("Column inventory changed " + k)
        marks = sorted(
            mark
            for mark, zone in bank["network"]["roles"].items()
            if zone == k and mark.startswith("S")
        )
        if not marks or len(marks) != r["count"]:
            raise ValueError("Missing column review terminals " + k)
        supply = [items[mark]["xyz"][:2] for mark in marks]
        extract = [items["E" + mark[1:]]["xyz"][:2] for mark in marks]
        covered = np.zeros(len(survey.points), dtype=bool)
        for mark, pt in zip(marks, supply, strict=True):
            node = items[mark]
            load = terminal(node["selection"], node["airflow"] / 3.6)
            if (
                node["selection"] != r["terminal"]["model"]
                or abs(load["mm"] - node["ports"][0]["mm"]) > 0.01
                or abs(load["throw_m"] - r["terminal"]["throw_m"]) > 0.0002
            ):
                raise ValueError("Reopened terminal throw " + mark)
            covered |= survey.distance(*pt) <= load["throw_m"]
        face = bank["network"]["nodes"][marks[0]]["diffuser"]["module_mm"]
        gap = survey.clearance(supply, extract, face, r["terminal"]["mm"])
        if (
            gap < survey.gap - 1e-7
            or abs(gap - r["column_gap_m"]) > 0.0002
            or len(covered) != r["column_check"]["grid_points"]
            or int(sum(covered)) != r["covered_points"]
            or np.mean(covered) < brief["limits"]["minimum_coverage"]
        ):
            raise ValueError("Reopened column clearance or coverage " + k)
        r["column_check"]["native"] = dict(
            supply=supply,
            extract=extract,
            gap_m=gap,
            covered=int(np.sum(covered)),
            total=len(covered),
            marks=marks,
        )
