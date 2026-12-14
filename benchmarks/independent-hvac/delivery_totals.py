"""Aggregate sealed issues after reveal. Never publish design files or station names."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from parity import read, require, sha
import quality
import seals

EMPTY = sha256(b"").hexdigest()


def issue_counts(files):
    return {
        ext: sum(
            path.lower().endswith("." + ext) and digest != EMPTY
            for path, digest in files.items()
        )
        for ext in ("rvt", "dwg", "pdf")
    }


def port_counts(archive, files):
    """Only count native observations tied to an issued RVT, never a draft."""
    models = [h for p, h in files.items() if p.lower().endswith(".rvt") and h != EMPTY]
    require(len(models) == 1, "Expected one issued model")
    capture = archive / "capture"
    frozen = (capture / "reopen.json").is_file()
    if not frozen:
        require("error" in read(capture / "services.json"), "No frozen reader failure")
        capture = archive / "diagnostic-development"
    model = read(capture / "reopen.json")["model"]
    require(
        models[0] == model["sha256"] == sha(capture / "submitted.rvt")
        and model["capture_sha256"] == sha(capture / "services.json"),
        "Observation is not for this submission",
    )
    data = read(capture / "services.json")
    ports = [(e["role"], p) for e in data["elements"] for p in e["connectors"]]
    terms = [
        p for role, p in ports if role == "DuctTerminal" and p["domain"] == "DomainHvac"
    ]
    return dict(
        frozen_reads=int(frozen),
        diagnostic_reads=int(not frozen),
        physical_ports=len(ports),
        open_ports=sum(p["physically_connected"] is False for _, p in ports),
        terminals=len(terms),
        terminal_open=sum(p["physically_connected"] is False for p in terms),
        terminal_zero=sum(p.get("flow_m3h") == 0 for p in terms),
        terminal_unknown=sum(p.get("flow_m3h") is None for p in terms),
        warnings=len(data["warnings"]),
    )


def aggregate(root, draw, review):
    labels = seals.reveal(root, draw, review)
    observed = read(root / "reviews.json")["observations"]
    result = quality.compare_all(observed, labels)
    receipt = dict(
        candidate=read(root / "freeze.json")["candidate"]["commit"],
        freeze=sha(root / "freeze.json"),
        draw=draw,
        review=review,
        comparison={k: v for k, v in result.items() if k not in ("roles", "cases")},
        rounds={},
    )
    for phase in seals.ROUNDS:
        proof = root / (phase + ".json")
        sealed = read(proof)
        rows = {party: Counter() for party in seals.PARTIES}
        for case, slot in seals.entries():
            key = (phase, case, slot)
            attempt = sealed["attempts"][case + slot]
            obs = observed["/".join(key)]
            group = rows[labels[case][slot]]
            group["issues"] += 1
            group["accepted"] += int(obs["valid"])
            group["elapsed_s"] += obs["elapsed_s"]
            counts = issue_counts(attempt["files"])
            group.update(counts)
            if counts["rvt"]:
                group.update(
                    port_counts(root.joinpath("reviews", *key), attempt["files"])
                )
            else:
                group["missing_rvt"] += 1
        for group in rows.values():
            group["elapsed_s"] = round(group["elapsed_s"], 3)
        receipt["rounds"][phase] = dict(locked=sha(proof), parties=rows)
    return receipt


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("draw")
    cli.add_argument("review")
    args = cli.parse_args()
    print(
        json.dumps(
            aggregate(args.root, args.draw, args.review), indent=2, allow_nan=False
        )
    )
