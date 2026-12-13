"""Promote independently screened geometry patterns on development sites only.

Run on the specified installation with screened retrieval disabled to avoid circular evidence.
"""

import argparse
import csv
import hashlib
import io
from pathlib import Path
from collections import Counter
from bsa.field import spaces, design
from judge import review, read
from source import records, buildings, store, DOI, NOTICE


def run(archive, out, limit):
    brief = read(Path(__file__).with_name("brief.json"))
    spaces.cases.cache_clear()
    base = spaces.cases()
    for label, rows in list(base.items()):
        base[label] = [(r, s) for r, s in rows if not r.get("scope")]
    s = io.StringIO()
    writer = csv.writer(s, lineterminator="\n")
    writer.writerow(
        "site building room kind area perimeter long short x y edge_m scope m3h bore_mm pa".split()
    )
    seen = set()
    bids = set()
    unique = set()
    attempts = 0
    errors = Counter()
    for model in buildings(records(archive), True):
        site = model["site"]
        if site in seen:
            continue
        units = spaces.homes(model["elements"])
        if not 2 <= len(units) <= 12:
            continue
        seen.add(site)
        try:
            proposal = design.plan(model, brief)
            result = review(model, brief, proposal)
        except (ValueError, ArithmeticError) as exc:
            errors[type(exc).__name__] += 1
            continue
        attempts += 1
        if attempts % 20 == 0:
            print("development", attempts, len(unique), flush=True)
        if any(
            not row["passed"] and row["test"] == "scope" for row in result["records"]
        ):
            continue
        bad = {c["object"] for c in result["records"] if not c["passed"]}
        errors.update(result["failed_by_type"])
        for u in proposal["units"]:
            if (
                u["failures"]
                or u["floor"] + "/" + u["unit"] in bad
                or u["transfer"]["remaining_m3h"] > 0.01
            ):
                continue
            rooms = units[u["unit"]]
            if any(r["id"] in bad for r in rooms):
                continue
            for r in rooms:
                ends = [
                    j
                    for j in u["branches"]
                    if j["room"] == r["id"] and j["service"] in ("S", "E")
                ]
                if len(ends) != 1:
                    continue
                branch = ends[0]
                p = spaces.polygon(r)
                sig = spaces.signature(p)
                key = (r["kind"], sig)
                if key in unique:
                    continue
                x0, y0, x1, y1 = p.bounds
                pt = spaces.Point(branch["points"][-1])
                edge = pt.distance(p.boundary)
                if edge < 0.45:
                    continue
                unique.add(key)
                bids.add(model["building"])
                writer.writerow(
                    [
                        site,
                        model["building"],
                        r["id"],
                        r["kind"],
                        *sig,
                        round((pt.x - x0) / (x1 - x0), 6),
                        round((pt.y - y0) / (y1 - y0), 6),
                        round(edge, 5),
                        "unit_checks",
                        branch["flow"],
                        branch["bore_mm"],
                        branch["pa"],
                    ]
                )
        if len(unique) >= limit and len(bids) >= 50:
            break
        if attempts >= 220:
            break
    data = s.getvalue().encode()
    meta = dict(
        source=DOI,
        credit=NOTICE,
        stage="Development only. One terminal per retained room, whole apartment passed independent room and route checks. Proposed transfer openings allowed. No construction approval or whole-building certification.",
        buildings=len(bids),
        attempted=attempts,
        unique_room_patterns=len(unique),
        development_failures=errors,
        sha256=hashlib.sha256(data).hexdigest(),
    )
    out.mkdir(exist_ok=True, parents=True)
    (out / "screened.csv").write_bytes(data)
    store(out / "screened.json", meta)
    print(meta)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--limit", type=int, default=600)
    a = p.parse_args()
    run(a.archive, a.out, a.limit)
