"""Read the retired development building's water trials without importing BSA."""

from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
import sys

import numpy as np
from pypdf import PdfReader

from check_program import read, require, sha
from check_schedule import hourly, match, replay
from check_coil_steps import verify_steps


def water(db, room, policy, option, expected):
    k = room["key"]

    def meter(name, signal):
        return hourly(db, name, signal)[2]

    energy = meter(k + " EMITTER", "Baseboard Hot Water Energy")
    rad = meter(k + " EMITTER", "Baseboard Radiant Heating Energy")
    conv = meter(k + " EMITTER", "Baseboard Convective Heating Energy")
    source = meter(None, "DistrictHeatingWater:Facility")
    pump = meter(None, "Pumps:Electricity")
    match(pump, meter(k + " PUMP", "Pump Electricity Energy"), "Pump input")
    match(
        source,
        meter(k + " WATERINPUT", "District Heating Water Energy"),
        "Water source",
    )
    match(energy, conv + rad, "Emitter thermal output")
    match(rad, option["radiant_fraction"] * energy, "Radiative component")
    error = np.zeros_like(rad)
    received = np.zeros_like(rad)
    areas = [math.dist(e["a"], e["b"]) * room["h"] - e["glass"] for e in room["edges"]]
    floor = policy["floor_share"]
    for name, fraction in [(k + "F", floor)] + [
        (k + "W" + str(i), (1 - floor) * area / sum(areas))
        for i, area in enumerate(areas)
        if area > 1e-6
    ]:
        actual = meter(name, "Surface Inside Face System Radiation Heat Gain Energy")
        error += abs(actual - fraction * rad)
        received += actual
    bad = np.flatnonzero(error > 1e-3 + 1e-6 * np.abs(rad))
    same = verify_steps(db, k, water=True)
    require(
        same["same_step_count"] == expected["coincident_steps"]
        and len(same["hours"]) == expected["mixed_h"],
        "Cooling overlap",
    )
    require(
        (len(bad), int(bad[0]) + 1 if len(bad) else None)
        == (expected["failed_h"], expected["first_failed_hour"]),
        "Hourly radiation evidence",
    )
    for name, values in [
        ("radiation", rad),
        ("error", error),
        ("surface", received),
        ("hot_water", energy),
        ("source", source),
        ("pump", pump),
    ]:
        match(expected[name + "_kwh"], values.sum() / 3.6e6, name)
    return dict(
        source_kwh=float(source.sum() / 3.6e6),
        error_kwh=float(error.sum() / 3.6e6),
        failed_h=len(bad),
        simultaneous=same["same_step_count"],
    )


def verify(root):
    info = read(root / "issue.json")
    require(sha(root / "plan.json") == info["sha256"]["Proposal"], "Plan identity")
    require(sha(root / "Performance.pdf") == info["report_sha256"], "PDF identity")
    body = " ".join(
        " ".join(
            p.extract_text() for p in PdfReader(root / "Performance.pdf").pages
        ).split()
    )
    brief = read(root / "inputs/brief.json")
    zones = {r["key"]: r for r in read(root / "inputs/building.json")["zones"]}
    study = read(root / "plan.json")["control_study"]
    data = study["radiant"]
    policy = brief["control_study"]["radiant"]
    chosen = study["selected"]
    require(
        data["policy"] == policy
        and data["baseline"] == chosen
        and data["installed"] is False
        and "radiant" not in study["attempts"][chosen],
        "Water setting or authority",
    )
    modes = ["base", "near_rating"]
    installed = {m: replay(root, m) for m in modes}
    for m in modes:
        require(
            "DistrictHeating:Water"
            not in (root / "energy" / m / "model.idf").read_text(encoding="ascii"),
            "Unapproved water heat",
        )
    expected = [(k, o) for k in data["targets"] for o in policy["options"]]
    require(
        expected == [(t["zone"], t["option"]) for t in data["trials"]],
        "Candidate population",
    )
    require(body.count("No emitter is installed.") == len(expected), "Water disclosure")
    checks = {}
    for trial in data["trials"]:
        i = trial["index"]
        key = trial["zone"]
        slot = study["attempts"][i]
        require(
            i > chosen
            and slot["radiant"]["key"] == key
            and trial["hold"] in slot["reasons"],
            "Installation hold",
        )
        for mode, tag in zip(modes, ["Primary", "Rating"], strict=True):
            before = installed[mode]
            result = replay(root, mode, i)
            wr = trial["results"][mode]
            path = root / "Control" / str(i) / mode
            with closing(
                sqlite3.connect(
                    (path / "eplusout.sql").resolve().as_uri() + "?mode=ro", uri=True
                )
            ) as db:
                q = water(db, zones[key], policy, trial["option"], wr)
            diff = result["metrics"]["hvac_kwh"] - before["metrics"]["hvac_kwh"]
            peak = result["metrics"]["peak_kw"] - before["metrics"]["peak_kw"]
            match(diff, wr["extra_kwh"], "Water electrical delta")
            match(peak, wr["extra_peak_kw"], "Water peak delta")
            require(
                wr["before_h"] == before["rooms"][key]["inside_h"]
                and wr["after_h"] == result["rooms"][key]["inside_h"],
                "Water trial comfort",
            )
            line = (
                f"{tag} "
                + " ".join(map(str, wr["before_h"] + wr["after_h"]))
                + f" {wr['unmet_h']:.2f} {diff:+.2f} {peak:+.3f} {wr['mixed_h']} {q['simultaneous']}"
            )
            require(
                line in body
                and f"{q['error_kwh']:.3f} {q['failed_h']} {wr['first_failed_hour'] or '-'}"
                in body,
                "Trial PDF",
            )
            if q["failed_h"] or q["simultaneous"] or result["failed"]:
                require(not trial["comparison_pass"], "Invalid water result accepted")
            if q["failed_h"]:
                require(
                    f"{mode} {key} Surface radiation balance" in slot["reasons"],
                    "Missing imbalance",
                )
            checks[str(i) + "-" + mode] = dict(
                **q,
                trial_h=wr["after_h"],
                change_kwh=diff,
                screen=trial["comparison_pass"],
            )
    return dict(installed_failed=installed["base"]["failed"], trials=checks)


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), allow_nan=False))
