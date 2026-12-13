"""Unseen sites, classified on the source records before any mechanical calculation."""

from collections import Counter, defaultdict
import hashlib
from itertools import groupby
import json
from pathlib import Path
import runpy

import shapely as sh
from bsa.field import spaces
from bsa.roomair import survey
from bsa.split_system import intake

HERE = Path(__file__).resolve().parent
earlier = runpy.run_path(str(HERE.parent / "exposure/exposure_cases.py"))
source = earlier["source"]
past = earlier["PAST"] | {"11786", "11860", "11277"}
screen_brief = earlier["platform"]["prior"]["B"]
brief = json.loads((HERE / "brief.json").read_bytes())
CLASSES = ("single", "mixed", "stack")


def typology(rows):
    residential = [
        q
        for q in rows
        if q["entity_type"] == "area" and q["unit_usage"] == "RESIDENTIAL"
    ]
    if not residential:
        return None
    if any(
        q["entity_type"] == "area" and q["unit_usage"] == "COMMERCIAL" for q in rows
    ):
        return "mixed"
    flats = {r["apartment_id"] for r in residential}
    levels = {r["floor_id"] for r in residential}
    units = {r["unit_id"] for r in residential}
    if "" in flats or "" in units:
        return None
    if len(flats) == len(units) == len(levels) == 1:
        return "single"
    if (
        len(levels) >= 8
        and min(len(units), len(flats)) >= 16
        and 200 <= len(rows) <= 2000
    ):
        return "stack"
    return None


def screen(m, use):
    groups = defaultdict(list)
    kinds = {}
    elevation = {}
    for e in m["elements"]:
        if e["category"] != "area" or e["kind"] in spaces.OUTDOOR:
            continue
        floor = e["floor"]
        elevation[floor] = min(e["z"], elevation.get(floor, e["z"]))
        if (
            e["usage"] not in ("RESIDENTIAL", "COMMERCIAL")
            or e["kind"] not in brief["kinds"]
            or not 2.54 <= e["h"] <= 3.2
        ):
            continue
        p = spaces.polygon(e)
        if p.geom_type != "Polygon" or p.interiors or not 9 <= p.area <= 27:
            continue
        w, h, *_ = spaces.frame(p)
        if min(w, h) < 2.7 or max(w, h) > 6.5 or p.area / (w * h) < 0.75:
            continue
        groups[floor].append(e["id"])
        kinds[e["id"]] = e["usage"]
    count = 1 if use == "single" else 4
    if sum(2 <= len(v) <= 9 for v in groups.values()) < count:
        return
    possible = {}
    for f, group in groups.items():
        if not 2 <= len(group) <= 9:
            continue
        part = dict(
            m, scope_ids=group, elements=[e for e in m["elements"] if e["floor"] == f]
        )
        try:
            info = intake.intake(part, screen_brief)
        except (ValueError, ArithmeticError, sh.errors.GEOSException):
            continue
        ids = [
            z["id"]
            for z in info["zones"]
            if z["windows"] and len(info["mounts"][z["key"]]) >= 5
        ]
        if 2 <= len(ids) <= 4:
            possible[f] = ids
    levels = sorted(elevation, key=lambda x: (elevation[x], x))
    blocks = []
    for ix in range(1 + len(levels) - count):
        run = levels[ix : ix + count]
        if not all(f in possible for f in run):
            continue
        group = sorted(k for f in run for k in possible[f])
        if use == "mixed" and len({kinds[k] for k in group}) != 2:
            continue
        blocks.append((-len(group), ix, group))
    if blocks:
        _, ix, group = min(blocks)
        scoped = dict(
            m, scope_ids=group, retrofit_levels=levels[ix : ix + count], use=use
        )
        survey.prepare(scoped, brief)
        return scoped


def candidates(archive):
    seen = set()
    for site, rows in groupby(source.records(archive), lambda r: r["site_id"]):
        if site in past or source.development(site):
            continue
        if site in seen:
            raise ValueError("Noncontiguous survey site")
        seen.add(site)
        buildings = defaultdict(list)
        for r in rows:
            buildings[r["building_id"]].append(r)
        for bid, batch in buildings.items():
            use = typology(batch)
            if use:
                try:
                    model = screen(source.normalize(site, bid, batch), use)
                except (ValueError, ArithmeticError, sh.errors.GEOSException):
                    continue
                if model:
                    yield model


def draw(archive, revision):
    def rank(q):
        return hashlib.sha256(
            f"{revision}/{q['site']}/{q['building']}".encode()
        ).digest()

    pool = sorted(candidates(archive), key=rank)
    selected = set(past)
    for label in CLASSES:
        chosen = next(
            e for e in pool if e["use"] == label and e["site"] not in selected
        )
        selected.add(chosen["site"])
        yield intake.intake(chosen, brief)


if __name__ == "__main__":
    import sys

    print(
        Counter((m["use"], len(m["scope_ids"])) for m in candidates(Path(sys.argv[1])))
    )
