"""Prospective source labels and geometric eligibility, before any design calculation."""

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
previous = runpy.run_path(str(HERE.parent / "operating/operating_cases.py"))
source = previous["source"]
past = previous["past"] | {
    c["site"]
    for c in json.loads((HERE.parent / "operating/evidence.json").read_bytes())[
        "frozen"
    ]["cases"]
}
brief = json.loads((HERE / "brief.json").read_bytes())
coarse = dict(previous["screen_brief"], kinds=brief["kinds"])
CLASSES = ("office", "community", "housing")
OFFICE = {"OFFICE", "OFFICE_SPACE"}


def typology(rows):
    areas = [r for r in rows if r["entity_type"] == "area"]
    usage = {a["unit_usage"] for a in areas}
    if usage == {"RESIDENTIAL", "PUBLIC"} and any(
        a["unit_usage"] == "PUBLIC" and a["entity_subtype"] in OFFICE for a in areas
    ):
        return "office"
    if {"RESIDENTIAL", "COMMERCIAL"} <= usage and any(
        a["unit_usage"] == "COMMERCIAL" and a["entity_subtype"] == "COMMUNITY_ROOM"
        for a in areas
    ):
        return "community"
    if (
        not any(a["entity_subtype"] in OFFICE | {"COMMUNITY_ROOM"} for a in areas)
        and previous["typology"](rows) == "stack"
    ):
        return "housing"
    return None


def eligible(model, use):
    if use == "housing":
        chosen = previous["screen"](model, "stack")
        if chosen:
            return dict(chosen, use=use)
        return None
    target = OFFICE if use == "office" else {"COMMUNITY_ROOM"}
    group = defaultdict(list)
    special = set()
    for e in model["elements"]:
        if (
            e["category"] != "area"
            or e["usage"] not in ("RESIDENTIAL", "PUBLIC", "COMMERCIAL")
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
        group[e["floor"]].append(e["id"])
        if e["kind"] in target and e["usage"] == (
            "PUBLIC" if use == "office" else "COMMERCIAL"
        ):
            special.add(e["id"])
    choices = []
    for f, ids in group.items():
        if not special.intersection(ids):
            continue
        part = dict(
            model,
            scope_ids=ids,
            elements=[e for e in model["elements"] if e["floor"] == f],
        )
        try:
            q = intake.intake(part, coarse)
        except (ValueError, ArithmeticError, sh.errors.GEOSException):
            continue
        candidates = sorted(
            z["id"]
            for z in q["zones"]
            if z["windows"] and len(q["mounts"][z["key"]]) >= 5
        )
        if 1 <= len(candidates) <= 4 and special.intersection(candidates):
            choices.append(
                (-len(candidates), min(z["z"] for z in q["zones"]), f, candidates)
            )
    if choices:
        _, _, f, ids = min(choices)
        chosen = dict(model, scope_ids=ids, retrofit_levels=[f], use=use)
        survey.prepare(chosen, brief)
        return chosen


def candidates(archive):
    seen = set()
    for site, group in groupby(source.records(archive), lambda r: r["site_id"]):
        if site in past or source.development(site):
            continue
        if site in seen:
            raise ValueError("Noncontiguous site")
        seen.add(site)
        buildings = defaultdict(list)
        for r in group:
            buildings[r["building_id"]].append(r)
        for bid, rows in buildings.items():
            use = typology(rows)
            if not use:
                continue
            try:
                chosen = eligible(source.normalize(site, bid, rows), use)
            except (ValueError, ArithmeticError, sh.errors.GEOSException):
                continue
            if chosen:
                yield chosen


def draw(archive, revision):
    def rank(q):
        return hashlib.sha256(
            f"{revision}/{q['site']}/{q['building']}".encode()
        ).digest()

    pool = sorted(candidates(archive), key=rank)
    taken = set(past)
    for use in CLASSES:
        chosen = next(q for q in pool if q["use"] == use and q["site"] not in taken)
        taken.add(chosen["site"])
        yield intake.intake(chosen, brief)


if __name__ == "__main__":
    import sys

    print(
        Counter((q["use"], len(q["scope_ids"])) for q in candidates(Path(sys.argv[1])))
    )
