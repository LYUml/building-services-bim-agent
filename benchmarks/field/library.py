"""Build the shipped geometry reference from development sites only."""

from pathlib import Path
import argparse
import csv
import hashlib
import io
import shapely as sh

from source import buildings, records, store, DOI, NOTICE, MD5
from bsa.field.spaces import polygon, signature, seed, homes


def build(archive, out):
    s = io.StringIO()
    writer = csv.writer(s, lineterminator="\n")
    writer.writerow(
        "site building room kind area perimeter long short x y edge_m".split()
    )
    sites = set()
    bids = set()
    unique = set()
    checked = set()
    total = 0
    rejected = 0
    for model in buildings(records(archive), True):
        site = model["site"]
        bid = model["building"]
        if site in sites:
            continue
        seen = set()
        for group in homes(model["elements"]).values():
            for e in group:
                try:
                    p = polygon(e)
                except ValueError:
                    rejected += 1
                    continue
                if p.area < 1 or (site, bid, e["id"]) in unique:
                    continue
                sig = signature(p)
                if min(sig) <= 0:
                    continue
                unique.add((site, bid, e["id"]))
                label = e["kind"]
                key = (label, sig)
                if key in seen:
                    continue
                seen.add(key)
                x, y, gap = "", "", ""
                if key not in checked and label in {
                    "ROOM",
                    "BEDROOM",
                    "LIVING_ROOM",
                    "LIVING_DINING",
                    "KITCHEN",
                    "BATHROOM",
                    "OFFICE",
                    "DINING",
                    "KITCHEN_DINING",
                }:
                    q = seed(p)
                    x0, y0, x1, y1 = p.bounds
                    u, v = (
                        round((q.x - x0) / (x1 - x0), 5),
                        round((q.y - y0) / (y1 - y0), 5),
                    )
                    test = sh.Point(x0 + (x1 - x0) * u, y0 + (y1 - y0) * v)
                    # Reconstruct rounded coordinates and test the entire envelope independently.
                    if (
                        p.covers(test.buffer(0.45))
                        and test.distance(p.boundary) >= 0.45
                    ):
                        x, y, gap = u, v, round(p.boundary.distance(test), 4)
                        checked.add(key)
                writer.writerow([site, bid, e["id"], label, *sig, x, y, gap])
                total += 1
                sites.add(site)
                bids.add((site, bid))
        if total >= 5500 and len(sites) >= 100:
            break
    raw = s.getvalue().encode()
    meta = dict(
        source=DOI,
        archive_md5=MD5,
        notice=NOTICE,
        changes="First residential building per eligible development site in archive order. Collapse duplicates by use and rounded area, perimeter and oriented dimensions per building. Only one seed per such signature globally. XY normalized to site-axis bounds. BSA-generated 450 mm clear test disks, no assertion of as-installed locations, ventilation performance or engineering approval.",
        buildings=len(bids),
        sites=len(sites),
        room_shapes=total,
        checked_seeds=len(checked),
        invalid_excluded=rejected,
        rooms_sha256=hashlib.sha256(raw).hexdigest(),
    )
    out.mkdir(exist_ok=True, parents=True)
    (out / "rooms.csv").write_bytes(raw)
    store(out / "rooms.json", meta)
    print(meta)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    build(a.archive, a.out)
