"""Reserve previously unexamined building identities before any model transfer.

Only the private operator uses this sampler. The production stations get
a neutral IFC filename. Do not distribute prior-use inventories or models.
"""

import argparse
import hashlib
from itertools import permutations
from pathlib import Path
import re

import pilots
import seals
from parity import read, require, sha

# Versioned repository records, exact deposited files, site and published use.
# Deliberately exclude unclassified exports and other versions of these sites.
POOL = {
    "Anoeta.ifc": (
        "23808860",
        4207262,
        "aacfb6f4a9e95fee3d7f73762223817d",
        "anoeta",
        "transport",
    ),
    "Jolastokieta.ifc": (
        "23808860",
        1149667,
        "e3d5136f38338323c6781e1e923f6c54",
        "jolastokieta",
        "industrial",
    ),
    "Longyearbyen.ifc": (
        "23808860",
        1516258,
        "14663ea2e7bced75299ed5dd2448f4ca",
        "longyearbyen",
        "housing",
    ),
    "certh_smarthouse_bim_file.ifc": (
        "18414845",
        8216241,
        "2a5feb74563c6734882de00ee3503a13",
        "certh-nzeb",
        "research-testbed",
    ),
    "craslabbim.ifc": (
        "7948116",
        67553572,
        "e20658f0d2d9e13c62363169b7fa3193",
        "cras-feup",
        "robotics-laboratory",
    ),
    "Rame_Tower.ifc": (
        "10937432",
        19540457,
        "8ca3c34bf7fde9f8379b07210fad96ff",
        "rame",
        "heritage-tower",
    ),
}
# Keep the public mapping for historical draw replay. New reservations must
# also exclude regenerated identifiers and retain the original fingerprints.
RETIRED = {"anoeta", "longyearbyen", "certh-nzeb"}
PREVIOUS = {
    # trial-lock.json, then repeat-lock.json. Each commits bytes, roots and members.
    "9ef07e92e7bc47008c60cd9f44b5d3bad356f65b8d82d363ea9c03fc714eba41",
    "c592a02f8319a457fd97705219510bbf3187c88ab244d244fa56f66c368d550f",
    "65ddba2b5653085344c431df50b12dcf2c4c14a3d85d8d17a09a14f10532c089",
    "994944e0029deeb857eb79eba01aa23c9dafaa6b9c0ed334d901f3e2bb29a183",
    "023218b9ed2ffe268c1f7ae1665cb77fd3944e6e56d8111a4f41afda88f6ad50",
    "05c8c40d00542572098ac3c15bb1cda38b2eead1362d00e83363e0a37d31e414",
}
REVIEW = (
    "seals.py",
    "contest.py",
    "visual_review.py",
    "host_request.py",
    "transport.py",
    "isolation.py",
    "REVIEW.md",
    "quality.py",
    "measurements.py",
    "delivery_totals.py",
    "ports.py",
    "parity.py",
    "pilots.py",
    "next_pilots.py",
)


def provenance(rules):
    reviewed = read(rules / "site-history.json")
    require(
        reviewed.keys() == {site for _, _, _, site, _ in POOL.values()},
        "Check original sites and re-exports for the whole pool",
    )
    records = {}
    for record in sorted({row[0] for row in POOL.values()}):
        v = read(rules / "records" / (record + ".json"))
        require(
            str(v["id"]) == record
            and v["pids"]["doi"]["identifier"] == "10.5281/zenodo." + record
            and v["is_published"] is True
            and v["is_draft"] is False
            and v["access"]["files"] == v["access"]["record"] == "public"
            and v["access"]["embargo"]["active"] is False
            and [lic["id"] for lic in v["metadata"]["rights"]] == ["cc-by-4.0"]
            and v["metadata"]["title"].strip()
            and v["metadata"]["creators"],
            "Confirm the public version, attribution and rights for " + record,
        )
        records[record] = v
    active = {}
    for name, (key, size, checksum, site, use) in POOL.items():
        entry = records[key]["files"]["entries"][name]
        require(
            entry["size"] == size and entry["checksum"] == "md5:" + checksum,
            "Provider file changed " + name,
        )
        row = reviewed[site]
        require(
            row["status"] in ("unused", "prior", "uncertain")
            and isinstance(row["evidence"], str)
            and row["evidence"].strip(),
            "Missing provenance review for " + site,
        )
        if row["status"] == "unused":
            require(site not in RETIRED, "Previously drawn site marked unused " + site)
            active[name] = dict(site=site, use=use, record=key, size=size, md5=checksum)
    return active


def select(catalog, freeze):
    """One uniformly ranked ordering of all admissible triples, without inspecting geometry."""
    choices = [
        names
        for names in permutations(sorted(catalog), len(seals.CASES))
        if len({catalog[n]["site"] for n in names}) == len(names)
        and len({catalog[n]["use"] for n in names}) == len(names)
    ]
    require(choices, "Insufficient distinct unused sites or uses")
    order = min(choices, key=lambda row: seals.digest(["hvac-sample/1", freeze, row]))
    return dict(zip(seals.CASES, order, strict=True))


def proposal(root, anchor):
    lock = seals.frozen(root, anchor)
    rules = root / "private/rules"
    for name in REVIEW:
        require(
            lock["rules"].get(name) == sha(Path(__file__).with_name(name)),
            "Sampling or review policy changed " + name,
        )
    prior = read(rules / "prior.json")
    seen = prior["unique"]
    require(
        type(prior["files"]) is int
        and prior["files"] >= len(seen) > 0
        and len({s["sha256"] for s in seen}) == len(seen)
        and all(
            re.fullmatch("[a-f0-9]{64}", s["sha256"])
            and isinstance(s["roots"], list)
            and isinstance(s["members"], list)
            and all(
                re.fullmatch("[A-Za-z0-9_$]{22}", guid)
                for guid in s["roots"] + s["members"]
            )
            for s in seen
        ),
        "Invalid exclusion register",
    )
    require(
        PREVIOUS <= {seals.digest(row) for row in seen},
        "Missing or altered identity from an earlier draw",
    )
    catalog = provenance(rules)
    names = select(catalog, anchor)
    return dict(
        freeze=anchor,
        files=names,
        pool=seals.digest(catalog),
        prior=sha(rules / "prior.json"),
        history=sha(rules / "site-history.json"),
    )


def reserve(root, anchor):
    return seals.commit(root / "sites.json", proposal(root, anchor))


def verify_source(folder, name):
    path = folder / name
    require(seals.local(path, folder), "Regular IFC required")
    _, size, checksum, _, _ = POOL[name]
    data = path.read_bytes()
    require(
        len(data) == size
        and hashlib.md5(data, usedforsecurity=False).hexdigest() == checksum,
        "Mismatch with the deposited model " + name,
    )
    require(data.lstrip().startswith(b"ISO-10303-21;"), "IFC exchange format")
    identity = pilots.signature(data)
    require(identity["roots"], "Missing IFC site identity " + name)
    return identity


def check_files(root, anchor, sites, folder):
    require(sha(root / "sites.json") == sites, "Reservation receipt")
    claimed = read(root / "sites.json")
    require(
        claimed == proposal(root, anchor), "Reserved set differs from frozen selection"
    )
    previous = read(root / "private/rules/prior.json")
    known = list(previous["unique"])
    names = claimed["files"]
    require(
        {p.name for p in folder.iterdir()} == set(names.values()),
        "Transfer only selected exports",
    )
    results = {}
    for tag, name in names.items():
        sig = verify_source(folder, name)
        conflicts = [
            dict(sha256=other["sha256"], reason=reason)
            for other in known
            if (reason := pilots.collisions(sig, other))
        ]
        results[tag] = dict(
            sha256=sig["sha256"], identity=seals.digest(sig), conflicts=conflicts
        )
        known.append(sig)
    return dict(
        sites=sites,
        prior=previous["files"],
        distinct=len(previous["unique"]),
        cases=results,
    )


def register(root, anchor, sites, folder):
    identity = check_files(root, anchor, sites, folder)
    seals.commit(root / "identities.json", identity)
    require(
        not any(r["conflicts"] for r in identity["cases"].values()),
        "Identity conflict. Retain the draw without replacement.",
    )
    models = {k: folder / n for k, n in read(root / "sites.json")["files"].items()}
    return seals.draw(root, anchor, models)


def receipts(root, anchor, paths):
    """Bind the reserved filenames and conflict checks to the blind draw."""
    sites = sha(root / "sites.json")
    names = read(root / "sites.json")["files"]
    folder = paths[seals.CASES[0]].parent
    require(
        paths == {k: folder / n for k, n in names.items()}, "Not the original transfer"
    )
    proof = check_files(root, anchor, sites, folder)
    require(
        proof == read(root / "identities.json")
        and not any(r["conflicts"] for r in proof["cases"].values()),
        "Identity review changed",
    )
    return dict(sites=sites, identities=sha(root / "identities.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("freeze")
    parser.add_argument("--register", nargs=2, metavar=("RESERVATION", "FOLDER"))
    args = parser.parse_args()
    if args.register:
        token, path = args.register
        print(register(args.root, args.freeze, token, Path(path)))
    else:
        print(reserve(args.root, args.freeze))
