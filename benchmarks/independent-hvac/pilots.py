"""Bind a stratified RETIME draw to a prior-use register before opening the files."""

import hashlib
from itertools import permutations
from pathlib import Path
import re

from parity import require, read, sha
from seals import CASES, commit, digest, draw, frozen

RECORD = "22125339"
TYPES = ("Educational", "SocialServices", "Residential")
FILES = {
    "Educational_Lisbon_Portugal.ifc": (74229094, "eedb6cb1504c52237d063508e05a3b03"),
    "SocialServices_Zilina_Slovakia.ifc": (
        15850378,
        "60d0525e0fc26ef4345278e8c4185d2a",
    ),
    "Residential_Tartu_Estonia.ifc": (77945449, "ce8bb6fc88aa8bbd297ae629a2907de6"),
    "Residential_Lisbon_Portugal.ifc": (57289787, "f38ca8f713b5660e53e18e11b5f29ad0"),
}
# Restrict the scan to identity fields. Neither dimensions nor room lists
# participate in choosing or excluding a case.
IDENTITY = re.compile(
    rb"=\s*IFC(SITE|BUILDING|PROJECT|WALL(?:STANDARDCASE)?|SPACE)\s*\(\s*'([a-zA-Z0-9_$]{22})'",
    re.I,
)


def signature(blob):
    roots, members = set(), set()
    for cls, guid in IDENTITY.findall(blob):
        cls = cls.upper()
        if cls in {b"SITE", b"BUILDING", b"PROJECT"}:
            roots.add(guid)
        else:
            members.add(guid)
    return dict(
        sha256=hashlib.sha256(blob).hexdigest(),
        roots=sorted(g.decode("ascii") for g in roots),
        members=sorted(g.decode("ascii") for g in members),
    )


def inventory(paths):
    unique = {}
    count = 0
    for p in paths:
        require(
            p.suffix.lower() == ".ifc",
            "IFC archive must be unpacked before registration",
        )
        count += 1
        blob = p.read_bytes()
        key = hashlib.sha256(blob).hexdigest()
        if key not in unique:
            unique[key] = signature(blob)
    require(count > 0, "Record development inputs before the draw")
    return dict(files=count, unique=[unique[key] for key in sorted(unique)])


def collisions(a, b):
    if a["sha256"] == b["sha256"]:
        return "identical bytes"
    if set(a["roots"]) & set(b["roots"]):
        return "common IFC site, building or project"
    overlap = set(a["members"]) & set(b["members"])
    if len(overlap) >= 3:
        return "shared wall or space identifiers"


def choose(metadata):
    require(
        str(metadata["id"]) == RECORD and metadata["access"]["files"] == "public",
        "source identity",
    )
    files = metadata["files"]["entries"]
    require(set(files) == set(FILES), "export list")
    for name, (size, checksum) in FILES.items():
        require(
            files[name]["size"] == size
            and files[name]["checksum"] == "md5:" + checksum,
            "source changed " + name,
        )
    choices = [
        names
        for names in permutations(sorted(files), 3)
        if tuple(n.split("_")[0] for n in names) == TYPES
        and len({n.split("_")[1] for n in names}) == 3
    ]
    require(len(choices) == 1, "Expected one eligible combination of uses and cities")
    return dict(zip(CASES, choices[0], strict=True))


def reserve(root, anchor):
    """Commit identities using frozen metadata before any IFC transfer."""
    frozen(root, anchor)
    rules = root / "private/rules"
    require(sha(Path(__file__)) == sha(rules / "pilots.py"), "sampling code changed")
    names = choose(read(rules / "record.json"))
    proposal = dict(
        freeze=anchor,
        source="10.5281/zenodo." + RECORD,
        files=names,
        prior=sha(rules / "prior.json"),
    )
    return commit(root / "sites.json", proposal)


def verify_file(name, path):
    require(
        path.name == name and path.is_file() and not path.is_symlink(),
        "original filename",
    )
    data = path.read_bytes()
    size, checksum = FILES[name]
    require(
        len(data) == size
        and hashlib.md5(data, usedforsecurity=False).hexdigest() == checksum,
        "repository checksum " + name,
    )
    require(data.lstrip().startswith(b"ISO-10303-21;"), "IFC exchange format")
    sig = signature(data)
    require(sig["roots"], "source identity unavailable " + name)
    return sig


def register(root, anchor, sites, folder):
    frozen(root, anchor)
    rules = root / "private/rules"
    require(
        sha(Path(__file__)) == sha(rules / "pilots.py")
        and sha(root / "sites.json") == sites,
        "site receipt",
    )
    names = choose(read(rules / "record.json"))
    receipt = read(root / "sites.json")
    require(
        receipt["freeze"] == anchor
        and receipt["files"] == names
        and receipt["prior"] == sha(rules / "prior.json"),
        "preselected sites",
    )
    prior = read(rules / "prior.json")
    require(prior["files"] >= len(prior["unique"]) > 0, "empty exclusion register")
    known = prior["unique"][:]
    results = {}
    paths = {}
    for tag, name in names.items():
        paths[tag] = folder / name
        sig = verify_file(name, paths[tag])
        conflicts = [
            dict(sha256=other["sha256"], reason=reason)
            for other in known
            if (reason := collisions(sig, other))
        ]
        results[tag] = dict(
            sha256=sig["sha256"], identity=digest(sig), conflicts=conflicts
        )
        known.append(sig)
    commit(
        root / "identities.json",
        dict(
            sites=sites,
            prior=prior["files"],
            distinct=len(prior["unique"]),
            cases=results,
        ),
    )
    require(
        not any(row["conflicts"] for row in results.values()),
        "Identity collision. Preserve draw for investigation.",
    )
    return draw(root, anchor, paths)
