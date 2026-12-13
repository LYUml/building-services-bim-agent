"""Blind geometric screening for simultaneous operation. No designs or predicted outcomes."""

from pathlib import Path
import hashlib
import json
import runpy
from collections import Counter, defaultdict

import shapely as sh
from bsa.field import spaces
from bsa.split_system import intake
from bsa.roomair import survey

HERE = Path(__file__).resolve().parent
platform = runpy.run_path(str(HERE.parent / "platform/platform_cases.py"))
source = platform["source"]
PAST = platform["PAST"] | {"11687", "11706", "848"}
B = json.loads((HERE / "brief.json").read_bytes())


def screen(m):
    use = platform["prior"]["classify"](m)
    if not use or m["site"] in PAST:
        return
    if use == "housing" and not (
        3 <= len({q["floor"] for q in m["elements"]}) <= 6
        and 180 <= len(m["elements"]) <= 750
    ):
        return
    possible = defaultdict(list)
    by_id = {}
    elevation = {}
    for e in m["elements"]:
        if e["category"] != "area" or e["kind"] in spaces.OUTDOOR:
            continue
        f = e["floor"]
        elevation[f] = min(elevation.get(f, e["z"]), e["z"])
        if (
            e["usage"] not in ("COMMERCIAL", "RESIDENTIAL")
            or e["kind"] not in B["kinds"]
            or not 2.54 <= e["h"] <= 3.2
        ):
            continue
        p = spaces.polygon(e)
        if p.geom_type != "Polygon" or p.interiors or not 9 <= p.area <= 27:
            continue
        w, h, *_ = spaces.frame(p)
        if min(w, h) < 2.7 or max(w, h) > 6.5 or p.area / (w * h) < 0.75:
            continue
        possible[f].append(e["id"])
        by_id[e["id"]] = e["usage"]
    if use != "housing" and "COMMERCIAL" not in by_id.values():
        return
    if use == "housing" and sum(len(k) >= 2 for k in possible.values()) < 3:
        return
    levels = sorted(elevation, key=lambda k: (elevation[k], k))
    available = {}
    for f, group in possible.items():
        if use != "commercial" and len(group) < 2:
            continue
        part = dict(
            m, scope_ids=group, elements=[e for e in m["elements"] if e["floor"] == f]
        )
        try:
            info = intake.intake(part, platform["prior"]["B"])
        except (ArithmeticError, ValueError, sh.errors.GEOSException):
            continue
        ids = [
            z["id"]
            for z in info["zones"]
            if z["windows"] and len(info["mounts"][z["key"]]) >= 5
        ]
        if (1 if use == "commercial" else 2) <= len(ids) <= 4:
            available[f] = ids
    count = 1 if use == "commercial" else 3
    candidates = []
    for i in range(len(levels) - count + 1):
        block = levels[i : i + count]
        if any(f not in available for f in block):
            continue
        ids = sorted(name for f in block for name in available[f])
        uses = {by_id[k] for k in ids}
        if use == "mixed" and len(uses) != 2:
            continue
        candidates.append((-len(ids), i, ids))
    if not candidates:
        return
    _, i, group = min(candidates)
    model = dict(m, scope_ids=group, retrofit_levels=levels[i : i + count], use=use)
    survey.prepare(model, B)
    return use, model


def candidates(archive):
    for m in source.buildings(source.records(archive), False):
        try:
            entry = screen(m)
        except (ValueError, sh.errors.GEOSException, ArithmeticError):
            continue
        if entry:
            yield entry


def draw(archive, revision):
    options = sorted(
        (
            hashlib.sha256(
                (revision + "/" + m["site"] + "/" + m["building"]).encode()
            ).hexdigest(),
            use,
            m,
        )
        for use, m in candidates(archive)
    )
    visited = set(PAST)
    for use in ("commercial", "mixed", "housing"):
        m = next(m for _, k, m in options if k == use and m["site"] not in visited)
        visited.add(m["site"])
        yield intake.intake(m, B)


if __name__ == "__main__":
    import sys

    print(
        Counter(
            (use, len(m["retrofit_levels"]), len(m["scope_ids"]))
            for use, m in candidates(Path(sys.argv[1]))
        )
    )
