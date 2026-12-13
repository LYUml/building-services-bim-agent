"""Geometry-only source screening. No mechanical score or solver in the draw."""

from pathlib import Path
import sys
from collections import Counter
import json
import shapely as sh
from bsa.field import spaces
from bsa.split_system import intake

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "field"))
import source  # noqa: E402

B = json.loads((HERE / "brief.json").read_bytes())
PAST = {"392", "11262", "1003", "210", "3432", "1194", "158", "11667", "11863", "11905"}


def classify(m):
    usage = {q["usage"] for q in m["elements"] if q["category"] == "area"}
    if "COMMERCIAL" in usage:
        return "mixed" if "RESIDENTIAL" in usage else "commercial"
    if "RESIDENTIAL" in usage:
        return "housing"


def zones(m, b=B):
    kind = classify(m)
    use = "RESIDENTIAL" if kind == "housing" else "COMMERCIAL"
    opts = []
    for e in m["elements"]:
        if (
            e["category"] != "area"
            or e["usage"] != use
            or e["kind"] not in b["kinds"]
            or not (2.54 <= e["h"] <= 3.2)
        ):
            continue
        p = spaces.polygon(e)
        if p.geom_type != "Polygon" or p.interiors or not 9 <= p.area <= 27:
            continue
        length, width, *_ = spaces.frame(p)
        if min(length, width) < 2.7 or length > 6.5 or p.area / (length * width) < 0.80:
            continue
        opts.append(e["id"])
    return sorted(opts)


def prepare(m):
    ids = zones(m)
    if not ids:
        return
    survey = intake.intake(dict(m, scope_ids=ids), B)
    return survey


def eligible(m):
    kind = classify(m)
    if m["site"] in PAST or not kind:
        return
    if kind == "housing":
        # Low-rise multi-unit buildings. Limit the source size before polygon processing.
        if not (
            2 <= len({e["floor"] for e in m["elements"]}) <= 3
            and 125 <= len(m["elements"]) <= 380
        ):
            return
        if not 3 <= len(zones(m)) <= 12:
            return
    survey = prepare(m)
    if not survey:
        return
    floors = {}
    for room in survey["zones"]:
        if room["windows"] and len(survey["mounts"][room["key"]]) >= 5:
            floors.setdefault(room["floor"], []).append(room["id"])
    minimum = 3 if kind == "housing" else 2
    good = sorted(
        (
            (-len(ids), floor, ids)
            for floor, ids in floors.items()
            if minimum <= len(ids) <= 5
        )
    )
    if not good:
        return
    count, floor, ids = good[0]
    return kind, dict(m, use=kind, scope_ids=sorted(ids), retrofit_level=floor)


def candidates(archive):
    for m in source.buildings(source.records(archive), False):
        try:
            r = eligible(m)
        except (ValueError, sh.errors.GEOSException):
            continue
        if r:
            yield r


def draw(archive, revision):
    import hashlib

    ranked = []
    for use, m in candidates(archive):
        key = hashlib.sha256(
            (revision + "/" + m["site"] + "/" + m["building"]).encode()
        ).hexdigest()
        ranked.append((key, use, m))
    used = set()
    for kind in ("commercial", "mixed", "housing"):
        model = next(
            m for key, typ, m in sorted(ranked) if typ == kind and m["site"] not in used
        )
        used.add(model["site"])
        yield intake.intake(model, B)


if __name__ == "__main__":
    print(Counter((k, len(m["scope_ids"])) for k, m in candidates(Path(sys.argv[1]))))
