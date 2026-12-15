"""Reconcile the redacted record for 6852f8a7 without publishing project files."""

from collections import Counter
from pathlib import Path
import json

import check_draw_receipt
from parity import read, require
import quality
import seals

BASE = Path(__file__).parent
ISSUES = "d0034a4b383e824b3793f8465948d2cdec7d33177be9ef3f39fe82519c409a2f"
TOTALS = "6ae008b29b9f0d4a7d65e7f75fce193a5dd6e82a942a4f1df0d848ee0d9a6a0e"


def differences(issues):
    """Signed BSA minus control, without scoring a rejected pair."""
    a, b = (issues[key]["diagnostic"] for key in ("augmented", "control"))
    out = {}
    for k in (*quality.SCALES, "pipe_m", "equipment"):
        if a[k] is None or b[k] is None:
            out[k] = None
            continue
        delta = a[k] - b[k]
        out[k] = dict(delta=delta)
        if k not in ("comfort_pct", "receptor_dba"):
            out[k]["relative_pct"] = 100 * delta / b[k] if b[k] else None
    return out


def verify(rows, totals):
    draw = read(BASE / "repeat-lock.json")
    first = read(BASE / "repeat-initial.json")
    initial = check_draw_receipt.verify_handoff(draw, first)
    require(
        totals["candidate"] == draw["contract"]["candidate"]["commit"]
        and rows["freeze"] == totals["freeze"] == first["freeze"]
        and rows["review"] == totals["review"]
        and rows["draw"] == totals["draw"] == first["draw"]
        and rows["initial"] == initial
        and rows["change_open"] == first["revision_start"],
        "Wrong study or change",
    )
    require(set(rows["records"]) == set(seals.CASES), "Missing case")
    # Public records are already labelled. Use positional keys for compare_all,
    # never publish the original private stations or their ordering.
    order = dict(zip(seals.SLOTS, seals.PARTIES, strict=True))
    mapping = dict.fromkeys(seals.CASES, order)
    inputs = {}
    seen = set()
    for phase in seals.ROUNDS:
        proof = totals["rounds"][phase]
        require(proof["locked"] == rows[phase], "Wrong issue commitment")
        groups = {party: Counter() for party in seals.PARTIES}
        for case, slot in seals.entries():
            party = order[slot]
            issues = rows["records"][case][phase]
            require(set(issues) == set(seals.PARTIES), "Missing party")
            record = issues[party]
            require(record["attempt"] not in seen, "Duplicate attempt")
            seen.add(record["attempt"])
            expected = set(seals.GATES)
            if phase == "revision":
                expected.add("change")
            gates = record["gates"]
            require(
                set(gates) == expected
                and set(gates.values()) <= {"pass", "fail", "pending"}
                and gates["native"] == gates["drawings"] == "fail",
                "All issues were rejected after native and drawing review",
            )
            counts = record["deliveries"]
            require(
                2 * record["physical_pairs"] + counts["open_ports"]
                == counts["physical_ports"]
                and record["traced"] <= counts["terminals"] - counts["terminal_open"]
                and counts["terminal_zero"] <= record["zero_air_ports"]
                and counts["frozen_reads"] == counts["rvt"] == 1,
                "Inconsistent reopened counts",
            )
            groups[party].update(counts)
            groups[party].update(issues=1, accepted=0)
            inputs["/".join((phase, case, slot))] = dict(valid=False)
        if phase == "initial":
            require(
                sorted(seen) == first["attempt_digests"], "Initial attempts changed"
            )
            require(
                all(
                    sum(g[k] for g in groups.values()) == count
                    for k, count in first["nonempty_files"].items()
                ),
                "First issue files changed",
            )
        for group in groups.values():
            group["elapsed_s"] = round(group["elapsed_s"], 3)
        require(
            {k: dict(v) for k, v in groups.items()} == proof["parties"],
            "Changed issue totals",
        )
    comparison = quality.compare_all(inputs, mapping)
    require(
        {k: v for k, v in comparison.items() if k not in ("roles", "cases")}
        == totals["comparison"],
        "Changed decision",
    )
    require(
        seals.digest(rows) == ISSUES and seals.digest(totals) == TOTALS,
        "Changed redacted record",
    )
    return {
        case: {phase: differences(group) for phase, group in phases.items()}
        for case, phases in rows["records"].items()
    }


if __name__ == "__main__":
    deltas = verify(
        read(BASE / "repeat-results.json"), read(BASE / "repeat-totals.json")
    )
    print(
        json.dumps(
            dict(diagnostic_only=True, differences=deltas), indent=2, allow_nan=False
        )
    )
