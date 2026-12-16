"""Independent occupied-hour replay of the fixed retrofit task and control history."""

from datetime import date, timedelta
import hashlib
import json
import math
from pathlib import Path
import sys

from check_program import read, require, sha

MODES = dict(base="Primary", near_rating="Rating", ground="Slab", partition="Wall")
SPEEDS = dict(comfort=0.1, sensitivity=0.2)
HOURS = tuple(24 * d + h for d in range(365) for h in range(9, 18))


def stamp(hour):
    if not hour:
        return "-"
    day = date(2025, 1, 1) + timedelta(days=(hour - 1) // 24)
    return f"{day:%m-%d} {hour % 24:02d}"


def observation(test, hour):
    values = test["readings"][HOURS.index(hour)]
    return [float(x) if math.isfinite(x) else None for x in values]


def inspect(old, new, row, tag, body):
    speed = row["vr_ms"]
    past, now = old["states"], new["states"]
    require(len(past) == len(now) == 3285, tag + " denominator")
    events = {}
    for h, a, b in zip(HOURS, past, now, strict=True):
        if a != b:
            events.setdefault(a + b, []).append(h)
    require(row["transitions"] == events, tag + " hours or direction")
    loss = sorted(h for p, v in events.items() if p.startswith("P") for h in v)
    gain = sorted(h for p, v in events.items() if p.endswith("P") for h in v)
    counts = [past.count("P"), now.count("P"), len(gain), len(loss)]
    require(
        [row[k] for k in ("before_h", "after_h", "gained_h", "lost_h")] == counts,
        tag + " totals",
    )
    if not events:
        return None
    line = " ".join(
        [
            tag,
            f"{speed:g}",
            *map(str, counts),
            str(len(events.get("PC", []))),
            str(len(events.get("PW", []))),
            stamp(loss[0] if loss else None),
            stamp(gain[0] if gain else None),
        ]
    )
    require(body.count(line) == 1, tag + " report row")
    result = dict(gained=len(gain), lost=len(loss))
    if loss:
        result["first_loss"] = dict(
            hour=loss[0],
            before=observation(old, loss[0]),
            after=observation(new, loss[0]),
        )
    return result


def audit_pair(before, after, declared, label, body, *, retained=None, findings=None):
    require(
        not declared["different"]
        and not declared["unavailable"]
        and before.keys() == after.keys() == declared["cases"].keys(),
        label + " cases",
    )
    changed = {}
    for mode, zones in before.items():
        target = after[mode]
        statement = declared["cases"][mode]
        prefix = label + " " + MODES[mode] + " "
        require(zones.keys() == target.keys() == statement.keys(), prefix + "room list")
        changed[mode] = {}
        for key, old in zones.items():
            new, report = target[key], statement[key]
            require(
                old.keys() == new.keys() == report.keys() == SPEEDS.keys(),
                prefix + key + " speeds",
            )
            for t, speed in SPEEDS.items():
                require(report[t]["vr_ms"] == speed, prefix + key + " speed")
                delta = inspect(old[t], new[t], report[t], prefix + key, body)
                if delta:
                    changed[mode].setdefault(key, {})[t] = delta
                    if retained is not None and key in retained and delta["lost"]:
                        require(
                            f"{mode} {key} lost occupied hours" in findings,
                            "Missing loss " + prefix + key,
                        )
        if not changed[mode]:
            require(
                body.count(prefix + "Stable " + " ".join(["-"] * 9)) == 1,
                prefix + "stable row",
            )
    return changed


def replay_cases(root, tag, *, index=None, modes=("base", "near_rating")):
    from check_schedule import replay

    folder = root / "energy" if index is None else root / "Control" / str(index)
    require(sha(folder / "annual.json") == tag, "Unbound annual record")
    report = read(folder / "annual.json")
    result = {}
    for mode in modes:
        trace = {}
        replay(root, mode, index, observed=trace)
        require(
            trace.keys() == report[mode]["zones"].keys() and trace,
            "Missing comfort readings",
        )
        result[mode] = trace
    return result


def signature(trace):
    rooms = {
        k: {t: data["states"] for t, data in zone.items()} for k, zone in trace.items()
    }
    return hashlib.sha256(
        json.dumps(rooms, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()


def verify_controls(root, body, installed):
    plan = read(root / "plan.json").get("control_study")
    if not plan:
        return {}
    selected = plan["selected"]
    trials = plan["attempts"]
    water = plan.get("radiant", {}).get("refinement", {})
    repeats = {row["index"] for row in water.get("trials", [])}
    cache = {}
    result = {}
    for n, trial in enumerate(trials):
        if "cases" not in trial:
            require("hourly" not in trial and trial["reasons"], "Unevaluated trial")
            continue
        current = cache[n] = replay_cases(root, trial["annual_sha256"], index=n)
        for m, values in current.items():
            require(
                signature(values) == trial["cases"][m]["occupied_sha256"],
                "Control state digest",
            )
            if n == selected:
                require(
                    signature(values) == signature(installed[m]),
                    "Selected hours differ from installation",
                )
        if not n or "minute_reference" in trial:
            require("hourly" not in trial, "Unpaired control reference")
            continue
        if "radiant" in trial:
            label, base = "Water", water["reference"] if n in repeats else selected
            affected = {trial["radiant"]["key"]}
        elif "fan_pa" in trial:
            label, base = "Fan", plan["ventilation_pressure"]["baseline"]
            affected = set()
        elif "preheat" in trial:
            label, base = "Start", 0
            affected = set(trial["preheat"])
        else:
            label, base = "Heat", 0
            affected = set(trial.get("room_heat_c", plan["targets"])) | set(
                trial.get("solar_targets", [])
            )
        require(
            0 <= base < n and base == trial["hourly"]["reference"], "Control reference"
        )
        tag = f"{label} {base} to {n}"
        shifts = audit_pair(cache[base], current, trial["hourly"], tag, body)
        for mode, rooms in shifts.items():
            for k, values in rooms.items():
                if k in affected or not any(q["lost"] for q in values.values()):
                    continue
                require(n != selected, "Changed protected hours " + tag + " " + k)
                if label != "Fan":
                    require(
                        f"{mode} {k} lost occupied hours" in trial["reasons"],
                        "Control loss missing " + tag + " " + k,
                    )
        result[tag] = shifts
    require(selected in cache, "Missing selected control replay")
    return result


def verify(previous, current):
    from pypdf import PdfReader

    old, new = [read(d / "issue.json") for d in (previous, current)]
    change = read(current / "revision.json")
    require(
        sha(previous / "issue.json") == change["previous_issue_sha256"]
        and sha(current / "revision.json") == new["sha256"]["Revision"]
        and sha(current / "plan.json") == new["sha256"]["Proposal"]
        and sha(current / "Performance.pdf") == new["report_sha256"],
        "Pair or report identity",
    )
    body = " ".join(
        " ".join(
            page.extract_text() for page in PdfReader(current / "Performance.pdf").pages
        ).split()
    )
    modes = []
    for m in MODES:
        present = [m in read(d / "energy/annual.json") for d in (previous, current)]
        require(present[0] == present[1], "Unmatched case " + m)
        if present[0]:
            modes.append(m)
    require({"base", "near_rating"} <= set(modes), "Required comparison cases")
    before, after = [
        replay_cases(d, info["sha256"]["Annual"], modes=modes)
        for d, info in ((previous, old), (current, new))
    ]
    retained = {k for k, q in change["rooms"].items() if q["retained"]}
    shifts = audit_pair(
        before,
        after,
        change["comfort_changes"],
        "Revision",
        body,
        retained=retained,
        findings=change["review"],
    )
    return dict(
        readings=["air_C", "radiant_C", "rh_pct", "PMV", "PPD_pct"],
        revision=shifts,
        controls=verify_controls(current, body, after),
    )


if __name__ == "__main__":
    print(
        json.dumps(
            verify(Path(sys.argv[1]), Path(sys.argv[2])), indent=2, allow_nan=False
        )
    )
