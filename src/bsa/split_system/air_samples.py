"""Convert declared CSV channels to SI and compare readings at identical times."""

import csv
from datetime import datetime
import math
from pathlib import Path

from bsa.project_inputs import load_json, same_json
from .acoustic_levels import dbmean
from .coincident import Coincident
from .rating_curve import LPS_PER_CFM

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


def read_map(path):
    m = load_json(path)
    if not isinstance(m, dict) or m.get("schema") != FORMAT:
        raise ValueError("Expected an air-log channel map")
    return m


def stations(targets, channels):
    """Bind each reported quantity to exactly one station in the issued plan."""
    expected = {}
    for key, unit, identity in targets:
        if key in expected:
            raise ValueError("Duplicate station in measurement plan " + key)
        expected[key] = unit, identity
    if not isinstance(channels, list):
        raise ValueError("Missing sensor map")
    for ch in channels:
        key = ch.get("target") if isinstance(ch, dict) else None
        if not isinstance(key, str) or key not in expected:
            raise ValueError("Unknown measurement station")
        unit, identity = expected[key]
        specified = ch.get("unit")
        if (
            not isinstance(specified, str)
            or UNITS.get(specified, (None, None))[1] != unit
            or not same_json(ch.get("station_id"), identity)
        ):
            raise ValueError("Incompatible unit or station identity at " + key)
    return expected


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
