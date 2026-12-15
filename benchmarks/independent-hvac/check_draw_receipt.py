"""Replay public hash links and site selection without opening private engineering work."""

import argparse
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import re

import next_pilots
from parity import read, require
import seals


def fingerprint(record):
    # seals.commit writes canonical JSON and exactly one trailing newline.
    return sha256(seals.encode(record) + b"\n").hexdigest()


def verify(receipt):
    locks = receipt["sha256"]
    require(
        set(locks) == {"contract", "reservation", "identities", "draw", "opening"}
        and all(fingerprint(receipt[k]) == v for k, v in locks.items()),
        "Receipt bytes differ",
    )
    timestamps = [
        datetime.fromisoformat(receipt[k])
        for k in ("frozen_utc", "reserved_utc", "first_transfer_utc")
    ]
    require(
        all(t.tzinfo is not None for t in timestamps)
        and timestamps[0] <= timestamps[1] <= timestamps[2],
        "Recorded events out of order",
    )
    lock = receipt["contract"]
    require(
        lock["brief"] == lock["rules"]["TASK.md"]
        and lock["candidate"]["comparison"]["control_imports_bsa"] is False
        and set(next_pilots.REVIEW) <= lock["rules"].keys(),
        "Study contract mismatch",
    )
    names = receipt["eligible_files"]
    require(
        names == sorted(set(names)) and set(names) <= next_pilots.POOL.keys(),
        "Unknown or duplicate eligibility",
    )
    catalog = {}
    for name in names:
        record, size, checksum, site, use = next_pilots.POOL[name]
        catalog[name] = dict(site=site, use=use, record=record, size=size, md5=checksum)
    files = next_pilots.select(catalog, locks["contract"])
    require(
        receipt["reservation"]
        == dict(
            freeze=locks["contract"],
            files=files,
            pool=seals.digest(catalog),
            prior=lock["rules"]["prior.json"],
            history=lock["rules"]["site-history.json"],
        ),
        "Reservation or sample mismatch",
    )
    proof = receipt["identities"]
    draw = receipt["draw"]
    require(
        proof["sites"] == locks["reservation"]
        and proof["prior"] >= proof["distinct"] > 0
        and set(proof["cases"]) == set(seals.CASES)
        and all(row["conflicts"] == [] for row in proof["cases"].values())
        and draw["sample"]
        == dict(sites=locks["reservation"], identities=locks["identities"])
        and draw["freeze"] == locks["contract"]
        and re.fullmatch("[0-9a-f]{64}", draw["commitment"]),
        "Draw evidence mismatch",
    )
    models = {k: row["sha256"] for k, row in proof["cases"].items()}
    require(
        models == draw["models"]
        and len(set(models.values())) == len(seals.CASES)
        and all(re.fullmatch("[0-9a-f]{64}", v) for v in models.values()),
        "Model identity mismatch",
    )
    inputs = {}
    for case in seals.CASES:
        common = {"model.ifc": models[case], "brief.md": lock["brief"]}
        common.update({"references/" + k: v for k, v in lock["references"].items()})
        for slot in seals.SLOTS:
            inputs[case + slot] = seals.digest(common)
    require(
        receipt["opening"] == dict(draw=locks["draw"], prior=None, inputs=inputs),
        "Different opening inputs",
    )
    return files


def verify_handoff(receipt, first):
    """Check the public link to the next round, without access to submissions."""
    verify(receipt)
    for name, field in (
        ("freeze", "contract"),
        ("draw", "draw"),
        ("opened", "opening"),
    ):
        require(first[name] == receipt["sha256"][field], "First issue identity")
    count = len(seals.CASES) * len(seals.SLOTS)
    require(
        first["phase"] == "initial"
        and first["prior"] is None
        and first["attempts"] == len(set(first["attempt_digests"])) == count
        and len(first["attempt_digests"]) == count
        and all(
            re.fullmatch("[0-9a-f]{64}", v)
            for v in [
                first["locked"],
                first["change_sha256"],
                *first["attempt_digests"],
            ]
        ),
        "Incomplete first issue commitment",
    )
    inputs = {}
    for case, slot in seals.entries():
        common = {
            "model.ifc": receipt["draw"]["models"][case],
            "brief.md": receipt["contract"]["brief"],
            "change.md": first["change_sha256"],
        }
        common.update(
            {"references/" + k: v for k, v in receipt["contract"]["references"].items()}
        )
        inputs[case + slot] = seals.digest(common)
    opening = dict(draw=first["draw"], prior=first["locked"], inputs=inputs)
    require(
        first["revision_opening"] == opening
        and first["revision_start"] == fingerprint(opening),
        "Changed revision opening",
    )
    return first["locked"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--first", type=Path)
    args = parser.parse_args()
    for case, name in verify(read(args.receipt)).items():
        print(case, name)
    if args.first:
        print(
            "Initial commitment", verify_handoff(read(args.receipt), read(args.first))
        )
