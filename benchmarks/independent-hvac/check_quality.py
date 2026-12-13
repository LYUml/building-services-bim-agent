"""Replay individual measurements on prior native captures. These are separate exercises."""

import argparse
import json
import math
from pathlib import Path

from check_shared_annual import calculate
from measurements import annual, distribution, receivers
from parity import read, require
import ports


def native(issue, folder, label):
    expected = read(Path(__file__).with_name("reopened-ports.json"))[label]
    summary = ports.summary(
        ports.verify(folder, issue / "Air.rvt", sorted(issue.glob("M-*/Drawing.dwg")))
    )
    require(
        summary == expected and summary["status"] == "pass",
        "Known development submission required",
    )
    table = distribution(read(folder / "services.json"))
    return dict(
        **table,
        observations_sha256=summary["observations_sha256"],
        duct_m=summary["duct_m"],
    )


def shared(issue, capture, label):
    result = native(issue, capture, label)
    performance = read(issue / "performance.json")
    signals = {}
    first = calculate(issue / "annual", performance, hourly=signals)
    values, rooms = annual(
        signals,
        {
            k: dict(occupied_ending_hours=list(range(9, 18)))
            for k in performance["annual"]["zones"]
        },
    )
    require(
        not first["failed"] and math.isclose(first["worst_unmet_h"], values["unmet_h"]),
        "Unmet hours",
    )
    require(
        math.isclose(min(first["min_hours"]) / 32.85, values["comfort_pct"]),
        "Comfort fraction",
    )
    require(abs(first["hvac_kwh"] - values["hvac_kwh"]) < 0.001, "Consumption")
    require(
        math.isclose(
            values["peak_kw"], performance["annual"]["hvac_peak_hour_kw"], abs_tol=1e-6
        ),
        "Peak demand",
    )
    for k, row in rooms.items():
        r = performance["annual"]["zones"][k]
        require(
            row["inside_h"]
            == [r[q]["inside_hours"] for q in ("comfort", "sensitivity")],
            "Room hours",
        )
    return dict(**result, **values, rooms=len(rooms))


def split(issue, capture):
    result = native(issue, capture, "split_changed")
    records = list(read(issue / "services.json")["noise"].values())
    require(len(records) == 1, "Single development calculation")
    record = records[0]
    observed = record["receivers"]
    levels = {r["id"]: r["sources_dba"] for r in observed}
    require(len(observed) == len(levels) == 206, "Missing receptor")
    critical, highest = receivers(levels, sorted(levels))
    for r in observed:
        k = r["id"]
        require(
            math.isclose(receivers({k: levels[k]}, [k])[1], r["sum_dba"], abs_tol=1e-6),
            "Energy sum",
        )
    require(
        critical == record["critical"] and math.isclose(highest, record["worst_dba"]),
        "Highest level",
    )
    return dict(**result, receptors=len(levels), receptor_dba=round(highest, 6))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in (
        "base",
        "base_capture",
        "change",
        "change_capture",
        "split",
        "split_capture",
    ):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    results = dict(
        scope="Separate development checks only. No pairing, grading or field claims.",
        shared_initial=shared(a.base, a.base_capture, "shared_original"),
        shared_revision=shared(a.change, a.change_capture, "shared_changed"),
        split_revision=split(a.split, a.split_capture),
    )
    print(json.dumps(results, indent=2, allow_nan=False))
