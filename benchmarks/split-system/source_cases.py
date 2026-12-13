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
PAST = {"392", "11262", "1003", "210", "3432", "1194", "158"}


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


if __name__ == "__main__":
    counts = Counter()
    for m in json.loads(Path(sys.argv[1]).read_bytes()):
        if m["site"] in PAST:
            continue
        try:
            trial = prepare(m)
        except (ValueError, sh.errors.GEOSException):
            continue
        if not trial:
            continue
        grouped = Counter()
        for q in trial["zones"]:
            n = len(trial["mounts"][q["key"]])
            if n and q["windows"]:
                grouped[q["floor"]] += 1
        if grouped:
            dev = source.development(m["site"])
            counts[(classify(m), dev)] += 1
            print(
                classify(m),
                m["building"] if dev else "holdout",
                sorted(grouped.values()),
                flush=True,
            )
    print(counts)
