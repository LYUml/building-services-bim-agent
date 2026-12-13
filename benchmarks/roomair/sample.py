"""Site-separated Swiss Dwellings holdout. Eligibility uses only building geometry."""

from pathlib import Path
import sys
import hashlib
import json
from collections import Counter
import shapely as sh
from bsa.roomair.survey import prepare, flatten
from bsa.field.spaces import frame

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "field"))
import source  # noqa: E402

EXCLUDED = {"392", "11262", "1003", "210"}
BRIEF = json.loads((HERE / "brief.json").read_text())


def qualify(m):
    if m["site"] in EXCLUDED:
        return
    e = m["elements"]
    count = sum(
        t["category"] == "area"
        and t["kind"] in BRIEF["kinds"]
        and t["usage"] == "RESIDENTIAL"
        and bool(t["unit"])
        for t in e
    )
    if not 7 <= count <= 20 or not 2 <= len({v["floor"] for v in e}) <= 4:
        return
    kinds = Counter(t["kind"] for t in e)
    if min(kinds[k] for k in ["WALL", "DOOR", "WINDOW"]) < count:
        return
    try:
        levels = prepare(m, BRIEF)
    except (ValueError, sh.errors.GEOSException):
        return
    if any(not lv["rooms"] or len(lv["rooms"]) > 12 for lv in levels):
        return
    rooms = flatten(levels)
    if count != len(rooms) or len({v["unit"] for v in rooms}) < 2:
        return
    irregular = 0
    for v in rooms:
        poly = sh.from_wkt(v["wkt"])
        a, c, *_ = frame(poly)
        if not (
            2.54 <= v["h"] <= 3.25
            and 8 <= poly.area <= 32
            and min(a, c) >= 2.55
            and max(a, c) >= 3.15
            and poly.area / (a * c) > 0.73
        ):
            return
        if not v["windows"]:
            return
        irregular += int(poly.area / (a * c) < 0.985)
    if not irregular:
        return
    return 0 if count <= 10 else 1 if count <= 14 else 2


def candidates(archive):
    counts = Counter()
    for m in source.buildings(source.records(archive), False):
        group = qualify(m)
        if group is not None:
            counts[group] += 1
            yield group, m
    print("Eligible building count", counts, flush=True)


def draw(archive, revision):
    pool = [[] for _ in range(3)]
    for band, m in candidates(archive):
        h = hashlib.sha256(
            (revision + "/" + m["site"] + "/" + m["building"]).encode()
        ).hexdigest()
        pool[band].append((h, m))
    seen = set()
    for group in pool:
        _, m = next(t for t in sorted(group) if t[1]["site"] not in seen)
        seen.add(m["site"])
        m["zones"] = flatten(prepare(m, BRIEF))
        yield m


if __name__ == "__main__":
    for _ in candidates(Path(sys.argv[1])):
        pass
