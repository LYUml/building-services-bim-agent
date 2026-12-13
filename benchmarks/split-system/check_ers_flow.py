"""Recompute simultaneous supply and return on the Iowa ERS real AHUs.

Naghmeh Ghalamsiah, Figshare 29297999 v3. Only the measured 20070823 folder
in 01_RBC-ASHRAE1312/Real/Summer is used. No archive members are distributed.
"""

import argparse
import csv
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys

from bsa import workspace

ORIGINAL = {
    "baseline.csv": "f0f21e338afe9cc962e2b957522162d797c9f7501ce2011c152561978556c092",
    "RetFan_Fail.csv": "bef15d68198f53c0c7226e458199ca9ae360cb3f5d255ca151c9888825a704a5",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(source, output, expected):
    if not workspace.allowed(source) or not workspace.intake_output(output):
        raise ValueError("Use a selected project workspace")
    if sha(source) != expected:
        raise ValueError("Source digest mismatch " + source.name)
    with source.open(newline="") as f:
        data = list(csv.DictReader(f))
    selected = [r for r in data if float(r["SF-SST"]) == 1]
    if len(data) != 1440 or len(selected) != 720:
        raise ValueError("Source intervals")
    output.mkdir(parents=True, exist_ok=False)
    record, mapping = output / "fan.csv", output / "map.json"
    with record.open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["time", "SA-CFM", "RA-CFM"])
        for row in selected:
            hhmm = row["TIME"].zfill(4)
            dt = datetime.strptime(row["DATE"].zfill(8) + hhmm, "%m%d%Y%H%M")
            writer.writerow([dt.isoformat(), row["SA-CFM"], row["RA-CFM"]])
    spec = dict(
        schema="bsa.air-log/1",
        time_column="time",
        interval_s=60,
        tolerance_s=0,
        channels=[
            dict(column="SA-CFM", target="AHU/supply_lps", unit="cfm"),
            dict(column="RA-CFM", target="AHU/return_lps", unit="cfm"),
        ],
    )
    mapping.write_text(json.dumps(spec), encoding="utf8")
    subprocess.run(
        [
            sys.executable, "-m", "bsa.cli", "coordination", "review-air-log",
            record, mapping, "--out", output / "analysis",
        ],
        check=True,
    )
    log = json.loads((output / "analysis/air-log.json").read_bytes())
    pair = log["simultaneous"]["flow"]["AHU"]
    if (
        log["status"] != "review"
        or log["construction_approved"]
        or log.get("basis")
        or "limit_lps" in pair
        or log["record_sha256"] != sha(record)
        or log["first"] != "2007-08-23T06:01:00"
        or log["last"] != "2007-08-23T18:00:00"
        or log["gaps"]
        or pair["samples"] != 720
        or pair["incomplete"]
    ):
        raise ValueError("Pair scope or cadence")
    delta = [
        (float(r["SA-CFM"]) - float(r["RA-CFM"])) * 0.3048**3 * 1000 / 60
        for r in selected
    ]
    peak = max(range(len(delta)), key=lambda i: abs(delta[i]))
    checks = [
        (pair["mean_signed_lps"], statistics.mean(delta)),
        (pair["mean_absolute_lps"], statistics.mean(map(abs, delta))),
        (pair["peak"]["difference_lps"], delta[peak]),
    ]
    stamp = datetime.fromisoformat(pair["peak"]["time"])
    if stamp.strftime("%H%M") != selected[peak]["TIME"].zfill(4) or any(
        not math.isclose(x, y, abs_tol=1e-9, rel_tol=0) for x, y in checks
    ):
        raise ValueError("Same-time difference or peak")
    return dict(
        source_sha256=expected,
        selected_sha256=sha(record),
        simultaneous=pair,
        excluded_fan_off=len(data) - len(selected),
        negative_return_outside_selection=sum(
            float(r["RA-CFM"]) < 0 for r in data if float(r["SF-SST"]) != 1
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    if out.exists():
        raise ValueError("Use a new output folder")
    report = dict(
        source="Ghalamsiah 2025, https://doi.org/10.6084/m9.figshare.29297999.v3",
        operation="SF-SST=1. Use source time and co-recorded flows. No fault classification.",
        project_measurements=False,
        results={
            name: check((args.source / name).resolve(), out / Path(name).stem, expected)
            for name, expected in ORIGINAL.items()
        },
    )
    (out / "replay.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps(report))
