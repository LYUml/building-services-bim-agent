"""Reduce a timestamped instrument export. No interpolation or implicit site sign-off."""

import csv
from copy import deepcopy
from datetime import datetime
import json
import math
from pathlib import Path

from bsa import workspace
from bsa.issue_files import save
from bsa.roomair.energy import sha
from .coincident import Coincident
from .rating_curve import LPS_PER_CFM
from .sound import dbmean

# Quantity, SI display unit, multiplier, offset. Volume and point speed are distinct.
UNITS = {
    "L/s": ("flow", "L/s", 1, 0),
    "m3/h": ("flow", "L/s", 1 / 3.6, 0),
    "m3/s": ("flow", "L/s", 1000, 0),
    "cfm": ("flow", "L/s", LPS_PER_CFM, 0),
    "m/s": ("speed", "m/s", 1, 0),
    "ft/min": ("speed", "m/s", 0.00508, 0),
    "Pa": ("pressure", "Pa", 1, 0),
    "kPa": ("pressure", "Pa", 1000, 0),
    "degC": ("temperature", "degC", 1, 0),
    "degF": ("temperature", "degC", 5 / 9, -32 * 5 / 9),
    "dBA": ("level", "dBA", 1, 0),
}
FORMAT = "bsa.air-log/1"


def targets(template):
    """Only observed fields can be mapped. IDs, XY, Z and model links stay immutable."""
    for name, room in template["rooms"].items():
        for field, unit in (
            ("supply_lps", "L/s"),
            ("return_lps", "L/s"),
            ("static_pa", "Pa"),
            ("control_c", "degC"),
        ):
            yield f"{name}/{field}", unit, room, field
        for i, p in enumerate(room["traverse"]):
            for field, unit in (("temperature_c", "degC"), ("speed_ms", "m/s")):
                yield f"{name}/{i + 1}/{field}", unit, p, field
    for key, w in template["windows"].items():
        yield f"window/{key}/dba", "dBA", w, "dba"


def suggested(template, fingerprint):
    return dict(
        schema=FORMAT,
        template_sha256=fingerprint,
        time_column="timestamp",
        interval_s=None,
        tolerance_s=None,
        instruments=None,
        calibration_due=None,
        channels=[dict(column=k, target=k, unit=u) for k, u, _, _ in targets(template)],
    )


def read_map(path):
    m = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(m, dict) or m.get("schema") != FORMAT:
        raise ValueError("Expected an air-log channel map")
    return m


def reduce_log(record, spec, *, service=None, observer=None):
    seconds, tolerance = spec.get("interval_s"), spec.get("tolerance_s")
    if (
        not all(
            type(v) in (int, float) and math.isfinite(v) for v in (seconds, tolerance)
        )
        or not 0 <= tolerance < seconds
    ):
        raise ValueError("Supply the source sampling interval and tolerance in seconds")
    columns = spec.get("channels")
    if not isinstance(columns, list) or not columns:
        raise ValueError("Missing sensor map")
    fields = [spec.get("time_column")]
    keys = []
    for m in columns:
        if (
            not isinstance(m, dict)
            or not isinstance(m.get("unit"), str)
            or m["unit"] not in UNITS
        ):
            raise ValueError("Unsupported air-log unit")
        fields.append(m.get("column"))
        keys.append(m.get("target"))
    if any(not isinstance(x, str) or not x.strip() for x in fields + keys) or any(
        len(set(items)) != len(items) for items in (fields, keys)
    ):
        raise ValueError("Expected unique channels and targets")
    simultaneous = Coincident(
        {ch["target"]: UNITS[ch["unit"]][1] for ch in columns}, service
    )
    series = [[] for _ in keys]
    gaps = []
    first = prev = None
    count = 0
    with Path(record).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        header = next(reader, [])
        if len({s.strip() for s in header}) != len(header) or not set(fields) <= set(
            header
        ):
            raise ValueError("Missing or duplicate CSV header")
        positions = [header.index(x) for x in fields]
        for r in reader:
            count += 1
            if len(r) != len(header):
                raise ValueError(f"Check CSV width on line {reader.line_num}")
            stamp = r[positions[0]].strip()
            if len(stamp) < 16:
                raise ValueError("Full ISO date and time required")
            now = datetime.fromisoformat(stamp)
            if prev is None:
                first = now
            else:
                if (prev.tzinfo is None) != (now.tzinfo is None):
                    raise ValueError("Mixed timestamp conventions")
                dt = (now - prev).total_seconds()
                if dt <= 0:
                    raise ValueError("Timestamps must increase strictly")
                if abs(dt - seconds) > tolerance:
                    gaps.append(
                        dict(after=prev.isoformat(), before=now.isoformat(), seconds=dt)
                    )
            prev = now
            values = {}
            for v, index, ch in zip(series, positions[1:], columns, strict=True):
                sample = r[index].strip()
                if not sample:
                    continue
                kind, _, factor, offset = UNITS[ch["unit"]]
                x = float(sample) * factor + offset
                if (
                    not math.isfinite(x)
                    or (kind in ("speed", "flow") and x < 0)
                    or (kind == "level" and not 0 <= x <= 180)
                ):
                    raise ValueError(f"Invalid {kind} sample on line {reader.line_num}")
                v.append(x)
                values[ch["target"]] = x
            simultaneous.add(now.isoformat(), values)
            if observer is not None:
                observer(now.isoformat(), values)
    if count < 2:
        raise ValueError("At least two timestamps required")
    rows = {}
    for s, ch in zip(series, columns, strict=True):
        kind, unit, _, _ = UNITS[ch["unit"]]
        rows[ch["target"]] = dict(
            column=ch["column"],
            input_unit=ch["unit"],
            unit=unit,
            samples=len(s),
            missing=count - len(s),
            minimum=min(s, default=None),
            maximum=max(s, default=None),
            average=(dbmean(s) if kind == "level" else math.fsum(s) / len(s))
            if s
            else None,
        )
    return dict(
        first=first.isoformat(),
        last=prev.isoformat(),
        timestamps=count,
        interval_s=seconds,
        tolerance_s=tolerance,
        gaps=gaps,
        channels=rows,
        simultaneous=simultaneous.result(),
        unmapped_columns=[n for n in header if n not in fields],
        note="Available samples only. No gap filling. Equal-duration energy mean for dBA, sample mean for other channels. Check instrument accuracy, timing and placement independently.",
    )


def bind(original, spec, summary, record_sha, template_sha):
    if spec.get("template_sha256") != template_sha:
        raise ValueError("Channel map belongs to another field template")
    t = deepcopy(original)
    refs = {k: (unit, row, field) for k, unit, row, field in targets(t)}
    for k, q in summary["channels"].items():
        if k not in refs or refs[k][0] != q["unit"]:
            raise ValueError("Unknown measurement or incompatible dimensions " + k)
        _, row, field = refs[k]
        if not q["missing"]:
            row[field] = q["average"]
    t.update(
        date=summary["first"][:10],
        calibration_due=spec.get("calibration_due"),
        instruments=spec.get("instruments"),
        record_sha256=record_sha,
        measured=True,
    )
    return t


def check_log(t, doc, spec, summary, record_sha, template_sha):
    """Replay the original samples, allowing only separate site observations to be filled."""
    expected = bind(t, spec, summary, record_sha, template_sha)
    for key, room in expected["rooms"].items():
        for name in ("drain_test_ok", "receptor_verified"):
            room[name] = doc["rooms"][key][name]
    if doc != expected:
        raise ValueError("Field observations differ from the reduced instrument log")
    return concerns(summary)


def excursion_targets(summary, review):
    """Flag individual excursions even where the reported mean meets a project target."""
    criteria = review["criteria"]
    for name, channel in summary["channels"].items():
        lo, hi = channel["minimum"], channel["maximum"]
        if lo is None:
            continue
        if name.startswith("window/"):
            outside = hi > criteria["window_dba"]
        else:
            zone, field = name.split("/", 1)
            room = review["rooms"][zone]
            if field in ("supply_lps", "return_lps"):
                target = room["target_lps"]
                outside = (
                    max(target - lo, hi - target) > criteria["flow_tolerance"] * target
                )
            elif field == "static_pa":
                target = room["fan_pa"]
                outside = (
                    max(target - lo, hi - target) > criteria["static_tolerance_pa"]
                )
            elif field.endswith("/speed_ms"):
                outside = hi >= criteria["max_air_speed_ms_exclusive"]
            else:
                continue
        if outside:
            yield name


def excursions(summary, review):
    return [
        "Check individual samples at " + name
        for name in excursion_targets(summary, review)
    ]


def concerns(summary):
    reasons = []
    if summary["gaps"]:
        reasons.append("Sampling interval outside the declared tolerance")
    if summary["first"][:10] != summary["last"][:10]:
        reasons.append("Select a single test date to verify calibration")
    for k, paired in summary["simultaneous"]["flow"].items():
        if paired.get("above_limit"):
            reasons.append("Check simultaneous supply and return at " + k)
    for k, traverse in summary["simultaneous"]["cooling"].items():
        if traverse["below_limit"]:
            reasons.append("Check simultaneous cooling distribution at " + k)
    reasons.extend(
        "Incomplete channel " + k
        for k, v in summary["channels"].items()
        if v["missing"]
    )
    return reasons


def run(record, mapping, out, issued=None):
    paths = [Path(record), Path(mapping)]
    out = Path(out).resolve()
    if issued:
        d = Path(issued)
        paths += [
            d / f
            for f in (
                "field-template.json",
                "issue.json",
                "Air.rvt",
                "reopened.json",
                "services.json",
            )
        ]
    if (
        not all(workspace.allowed(p) for p in paths)
        or not workspace.intake_output(out)
        or out.exists()
    ):
        raise ValueError("Use project files and a new output folder")
    hashes = list(map(sha, paths))
    spec = read_map(mapping)
    service = None
    if issued:
        info = json.loads(paths[3].read_bytes())["sha256"]
        if [info[k] for k in ("Traverse", "Revit", "Readback", "Services")] != [
            hashes[2],
            *hashes[4:],
        ]:
            raise ValueError("Changed issue or template")
        service = json.loads(paths[6].read_bytes())
    summary = reduce_log(record, spec, service=service)
    summary.update(
        record_sha256=hashes[0],
        map_sha256=hashes[1],
        status="review",
        pending=concerns(summary),
        construction_approved=False,
    )
    if issued:
        original = json.loads(paths[2].read_bytes())
        if any(
            original["basis"][k] != info[k]
            for k in ("Model", "Brief", "Revit", "Readback", "Services")
        ):
            raise ValueError("Stale template basis")
        candidate = bind(original, spec, summary, hashes[0], hashes[2])
        summary.update(template_sha256=hashes[2], basis=original["basis"])
        summary["pending"].append(
            "Confirm the site tests and run check-split-measurements"
        )
    elif spec.get("template_sha256"):
        raise ValueError("Provide the issued model for a mapped traverse")
    else:
        summary["pending"].append("No link to an issued model")
    if hashes != list(map(sha, paths)):
        raise ValueError("Changed measurement input")
    out.mkdir(parents=True, exist_ok=False)
    save(out / "air-log.json", summary)
    if issued:
        save(out / "measurements.json", candidate)
    return dict(
        status="review",
        summary=str(out / "air-log.json"),
        measurements=str(out / "measurements.json") if issued else None,
        channels=len(summary["channels"]),
        timestamps=summary["timestamps"],
        timing_exceptions=len(summary["gaps"]),
        pending=len(summary["pending"]),
        construction_approved=False,
    )
