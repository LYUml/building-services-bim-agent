"""Check published BMS flow and differential pressure without binding to a project.

Melgaard et al., Aalborg University, v3, CC BY 4.0.
https://zenodo.org/records/10673763
https://doi.org/10.1016/j.dib.2024.110326 (Table 9, units and corrections)
"""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys

from bsa import workspace

SOURCE = "c9c4cd86cac80898fa5ea91dcab4ba3142298d4af85ae6a6481338d00054e11e"
FIELDS = [
    "timestamp",
    "Ventilation:Fan__air_flow__supply",
    "Ventilation:Fan__pressure_difference__supply",
]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check(sample, output):
    if not workspace.allowed(sample) or not workspace.intake_output(output):
        raise ValueError("Use the selected project workspace or runs")
    if sha(sample) != SOURCE:
        raise ValueError(
            "Expected dataset__2023_09_02__2023_10_04.csv from Zenodo 10673763 v3"
        )
    output.mkdir(parents=True, exist_ok=False)
    stream = output / "supply.csv"
    with (
        sample.open(encoding="utf-8-sig", newline="") as handle,
        stream.open("x", encoding="utf-8", newline="") as f,
    ):
        reader = csv.DictReader(handle, delimiter=";")
        records = [[r[k] for k in FIELDS] for r in reader]
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        writer.writerows(records)
    spec = dict(
        schema="bsa.air-log/1",
        time_column=FIELDS[0],
        interval_s=300,
        tolerance_s=0,
        channels=[
            dict(column=FIELDS[1], target="supply", unit="m3/h"),
            dict(column=FIELDS[2], target="pressure", unit="Pa"),
        ],
    )
    mapping = output / "map.json"
    mapping.write_text(json.dumps(spec, indent=2), encoding="utf8")
    target = output / "analysis"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "bsa.cli",
            "coordination",
            "review-air-log",
            stream,
            mapping,
            "--out",
            target,
        ],
        check=True,
    )
    r = json.loads((target / "air-log.json").read_bytes())
    if (
        r["gaps"]
        or r["timestamps"] != 9504
        or r["record_sha256"] != sha(stream)
        or r["status"] != "review"
        or r["construction_approved"]
        or r.get("basis")
    ):
        raise ValueError("Supply log scope, cadence or checksum")
    for pos, (tag, unit, scale) in enumerate(
        (("supply", "L/s", 3.6), ("pressure", "Pa", 1)), 1
    ):
        a = [float(row[pos]) / scale for row in records]
        q = r["channels"][tag]
        if (
            q["unit"] != unit
            or q["samples"] != len(a)
            or q["missing"]
            or any(
                abs(q[k] - v) > 1e-10
                for k, v in dict(
                    average=statistics.mean(a), maximum=max(a), minimum=min(a)
                ).items()
            )
        ):
            raise ValueError("Incorrect reduction of " + tag)
    report = dict(
        source_sha256=SOURCE,
        selected_sha256=sha(stream),
        columns=FIELDS,
        origin="Melgaard et al., 2024, Zenodo 10673763 v3, CC BY 4.0",
        operation="Copy three source columns verbatim from semicolon to comma CSV. Include idle and operating samples.",
        timestamps=len(records),
        zero_flows=sum(float(row[1]) == 0 for row in records),
        channels=r["channels"],
        project_measurements=False,
    )
    (output / "replay.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("sample", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    print(json.dumps(check(a.sample.resolve(), a.output.resolve())))
