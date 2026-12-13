"""Swiss Dwellings v3, Standfest et al., CC BY 4.0. Only normalize, never infer plant."""

import hashlib
import argparse
import csv
import io
import json
from pathlib import Path
import zipfile
from collections import defaultdict
from itertools import groupby
from functools import lru_cache

DOI = "https://doi.org/10.5281/zenodo.7788422"
MD5 = "3b7915ecd5bf8e492a3e78c598b74123"
NOTICE = "Swiss Dwellings v3, Matthias Standfest et al. / Archilyse AG, CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ . Extracted building, renamed keys, metric WKT. Heights may include defaults. No MEP as-built evidence."


def hashed(s):
    return hashlib.sha256(s.encode()).hexdigest()


@lru_cache(None)
def development(site):
    return int(hashed("bsa-site-v1/" + site), 16) % 10 < 6


def records(archive):
    with archive.open("rb") as fp:
        if hashlib.file_digest(fp, "md5").hexdigest() != MD5:
            raise ValueError("Unexpected Zenodo archive")
    with (
        zipfile.ZipFile(archive) as z,
        z.open("swiss-dwellings-v3.0.0/geometries.csv") as stream,
    ):
        yield from csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig"))


def normalize(site, bid, rows):
    model = dict(
        site=site,
        building=bid,
        source=DOI,
        credit=NOTICE,
        units="metres, +X east +Y north +Z up",
        elements=[],
    )
    for n, r in enumerate(rows):
        use = r["entity_type"]
        fid = r["floor_id"]
        key = (
            fid + "-" + r["area_id"].split(".")[0] if use == "area" else f"{use[0]}{n}"
        )
        model["elements"].append(
            dict(
                id=key,
                floor=fid,
                unit=r["unit_id"],
                usage=r["unit_usage"],
                category=use,
                kind=r["entity_subtype"],
                z=float(r["elevation"]),
                h=float(r["height"]),
                wkt=r["geometry"],
            )
        )
    return model


def buildings(rows, dev):
    seen = set()
    for site, group in groupby(rows, lambda r: r["site_id"]):
        if development(site) != dev:
            continue
        if site in seen:
            raise ValueError("Noncontiguous site " + site)
        seen.add(site)
        by = defaultdict(list)
        for row in group:
            by[row["building_id"]].append(row)
        for bid, items in by.items():
            yield normalize(site, bid, items)


def store(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        json.dumps(data, separators=(",", ":"), allow_nan=False).encode() + b"\n"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    p.add_argument("dev", type=Path)
    p.add_argument("--limit", type=int, default=200)
    args = p.parse_args()
    from itertools import islice

    for b in islice(buildings(records(args.archive), True), args.limit):
        store(args.dev / (b["building"] + ".json"), b)
