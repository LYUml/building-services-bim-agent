"""Replay Aalborg University server room measurements. No observations belong to a BSA project.

Melgaard, Juul, Nielsen and Jensen, 2026, Zenodo v5, CC BY 4.0.
https://doi.org/10.5281/zenodo.21262042
"""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys

from bsa import workspace

SOURCE = "b1238a51109d190b7886cd4a1f4be67da6f1e3846ba533c71834d17e1d3b63a0"


def replay(record, output):
    if not workspace.allowed(record) or not workspace.intake_output(output):
        raise ValueError("Use the project workspace or runs")
    if hashlib.sha256(record.read_bytes()).hexdigest() != SOURCE:
        raise ValueError("Supply AAU_air_speed_50_percent_load_period.csv, Zenodo v5")
    output.mkdir(parents=True, exist_ok=False)
    mapping = output / "map.json"
    channels = [
        dict(column=f"velocity {i}", target=f"AAU-{i}", unit="m/s")
        for i in range(1, 17)
    ]
    spec = dict(
        schema="bsa.air-log/1",
        time_column="Time [Date/Time]",
        interval_s=10,
        tolerance_s=1,
        channels=channels,
    )
    mapping.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    target = output / "analysis"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "bsa.cli",
            "coordination",
            "review-air-log",
            record,
            mapping,
            "--out",
            target,
        ],
        check=True,
    )
    data = json.loads((target / "air-log.json").read_bytes())
    if (
        data["record_sha256"] != SOURCE
        or data["status"] != "review"
        or data["construction_approved"]
        or data.get("basis")
        or data["timestamps"] != 7601
        or len(data["channels"]) != 16
        or data["gaps"]
        != [
            dict(
                after="2024-09-18T14:08:42", before="2024-09-18T14:27:14", seconds=1112
            )
        ]
    ):
        raise ValueError("Check sampling discontinuity and observation scope")
    with record.open(encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    for slot in channels:
        obs = data["channels"][slot["target"]]
        vals = [float(r[slot["column"]]) for r in rows]
        if (
            obs["samples"] != len(vals)
            or obs["missing"]
            or obs["unit"] != "m/s"
            or (obs["minimum"], obs["maximum"]) != (min(vals), max(vals))
            or not math.isclose(
                obs["average"], statistics.mean(vals), rel_tol=0, abs_tol=1e-12
            )
        ):
            raise ValueError("Check channel " + slot["column"])
    print("Checked 121616 air speeds. One timing exception. No site acceptance.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("record", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    replay(args.record.resolve(), args.out.resolve())
