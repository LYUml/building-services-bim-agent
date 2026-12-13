"""New sites only. Screen an installation band against the architecture, never run a design here."""

from pathlib import Path
import runpy
import json
import hashlib
from bsa.split_system import intake
from bsa.field import spaces
import shapely as sh

HERE = Path(__file__).resolve().parent
prior = runpy.run_path(str(HERE.parent / "split-system" / "source_cases.py"))
source = prior["source"]
PAST = prior["PAST"] | {"11707", "11433", "3442"}
B = json.loads((HERE / "brief.json").read_bytes())


def eligible(m):
    if m["site"] in PAST:
        return
    kind = prior["classify"](m)
    if not kind:
        return
    use = "RESIDENTIAL" if kind == "housing" else "COMMERCIAL"
    if kind == "housing" and not (
        2 <= len({e["floor"] for e in m["elements"]}) <= 3
        and 125 <= len(m["elements"]) <= 380
    ):
        return
    ids = []
    for e in m["elements"]:
        if (
            e["category"] != "area"
            or e["usage"] != use
            or e["kind"] not in B["kinds"]
            or not 2.54 <= e["h"] <= 3.2
        ):
            continue
        p = spaces.polygon(e)
        if p.geom_type != "Polygon" or p.interiors or not 9 <= p.area <= 27:
            continue
        length, width, *_ = spaces.frame(p)
        if (
            min(length, width) >= 2.7
            and length <= 6.5
            and p.area / (length * width) >= 0.75
        ):
            ids.append(e["id"])
    least = {"commercial": 1, "mixed": 2, "housing": 4}[kind]
    if len(ids) < least or (kind == "housing" and len(ids) > 12):
        return
    survey = intake.intake(dict(m, scope_ids=ids), prior["B"])
    floors = {}
    for z in survey["zones"]:
        if not z["windows"]:
            continue
        # A clear strip on the architectural survey. Recompute actual device fit after the draw.
        bays = survey["mounts"][z["key"]]
        count = sum(
            any(hi - lo >= 0.1 - 1e-6 for span, lo, hi in v["depths"]) for v in bays
        )
        if count >= 5:
            floors.setdefault(z["floor"], []).append(z["id"])
    pool = sorted(
        (-len(group), floor, group)
        for floor, group in floors.items()
        if least <= len(group) <= 5
    )
    if not pool:
        return
    _, floor, group = pool[0]
    return kind, dict(m, scope_ids=sorted(group), retrofit_level=floor, use=kind)


def candidates(archive):
    for m in source.buildings(source.records(archive), False):
        try:
            r = eligible(m)
        except (ValueError, sh.errors.GEOSException, ArithmeticError):
            continue
        if r:
            yield r


def draw(archive, revision):
    order = sorted(
        (
            hashlib.sha256(
                (revision + "/" + m["site"] + "/" + m["building"]).encode()
            ).hexdigest(),
            k,
            m,
        )
        for k, m in candidates(archive)
    )
    used = set()
    for kind in ("commercial", "mixed", "housing"):
        m = next(m for _, k, m in order if k == kind and m["site"] not in used)
        used.add(m["site"])
        yield intake.intake(m, B)
