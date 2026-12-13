"""Read-only diagnostic after unblinding. Never modify the paired submissions."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy


BASE = Path(__file__).resolve().parents[1]
calibration = runpy.run_path(str(BASE / "exposure/verify_ratings.py"))
read, sha = calibration["read"], calibration["sha"]
check = runpy.run_path(str(BASE / "split-system/verify_evidence.py"))["gate"]


def audit(trial):
    record = read(trial / "evidence.json")
    paired = trial / "paired"
    if (
        check(record) != record["gate"]
        or record["visual"] != read(paired / "visual.json")
        or record["frozen"] != read(paired / "frozen.json")
        or read(trial / "sealed-submissions.json")["review_sha256"]
        != sha(paired / "anonymous.json")
    ):
        raise ValueError("Expected a completed locked trial")
    items = []
    for r in record["submissions"]:
        case, slot = r["case"], r["slot"]
        d = paired / case
        logs = d / (slot + "-records") / "plant"
        events = [
            json.loads(q) for q in (logs / "trace.jsonl").read_bytes().splitlines()
        ]
        commands = [
            q["item"]
            for q in events
            if q["type"] == "item.completed"
            and q["item"]["type"] == "command_execution"
        ]
        exits = [
            q["exit_code"]
            for q in commands
            if "bsa coordination design-room-air " in q["command"]
        ]
        plan = d / (slot + "-plan.json")
        issue = d / (slot + "-issue")
        if sha(plan) != r["plan_sha256"] or sha(issue / "plan.json") != sha(plan):
            raise ValueError("Changed decisions")
        ordered = sorted(read(plan)["choices"], key=lambda v: v["key"])
        values = json.dumps(
            ordered, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        keys = [z["key"] for z in r["rooms"]]
        items.append(
            dict(
                case=case,
                arm=r["arm"],
                prompt_sha256=sha(logs / "prompt.txt"),
                choices_sha256=sha256(values.encode()).hexdigest(),
                design_command_exits=exits,
                annual_sensitivity=calibration["reconcile"](issue / "energy", keys),
            )
        )
    return dict(
        revision=record["frozen"]["revision"],
        locked_review=sha(paired / "visual.json"),
        submissions=items,
        release_credit=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    proof = audit(args.trial)
    with args.output.open("x", encoding="utf8", newline="\n") as out:
        json.dump(proof, out, indent=2, allow_nan=False)
        out.write("\n")
