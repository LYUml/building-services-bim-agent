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
from check_hourly import collect
from check_schedule import match, replay
from check_coil_steps import verify_steps


def water(db, room, policy, option, expected):
    k = room["key"]

    meter = collect(db)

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


def paired(root, study, body):
    group = study["radiant"]
    if "refinement" not in group:
        return [], {}
    data = group["refinement"]
    original = group["trials"]
    trials = data["trials"]
    old = data["original_steps"]
    base = study["selected"]
    reference = data["reference"]
    coarse = read(root / "Control" / str(base) / "annual.json")
    require(
        old
        == coarse["base"]["zone_timesteps_per_hour"]
        == coarse["near_rating"]["zone_timesteps_per_hour"],
        "Original resolution",
    )
    expected = [
        t["index"]
        for t in original
        if any(q["failed_h"] for q in t["results"].values())
    ]
    require(data["failed"] == expected, "Incorrect retry cause")
    if old == 60 or not expected:
        require(reference is None and not trials, "Unnecessary finer comparison")
        return [], {}
    require(
        isinstance(reference, int)
        and reference > max(t["index"] for t in original)
        and study["attempts"][reference]["minute_reference"] == base
        and [t["original"] for t in trials] == expected,
        "Missing or repeated paired trial",
    )
    for t in trials:
        slot = t["index"]
        prev = t["original"]
        require(
            slot > reference
            and study["attempts"][prev]["radiant"] == study["attempts"][slot]["radiant"]
            and f"Repeat of Control/{prev} with Control/{reference} as reference."
            in body,
            "Retry equipment or report",
        )
    output = {}
    for mode in ("base", "near_rating"):
        for i, j in [(base, reference), *((t["original"], t["index"]) for t in trials)]:
            data1, data2 = [root / "Control" / str(tag) for tag in (i, j)]
            one, two = [read(x / "annual.json")[mode] for x in (data1, data2)]
            require(
                two["zone_timesteps_per_hour"] == 60
                and one["zone_timesteps_per_hour"] == old
                and sha(data1 / mode / "climate.epw")
                == sha(data2 / mode / "climate.epw"),
                "Changed resolution or weather",
            )
            for file in ("in.idf", "model.idf"):
                x, y = [
                    (case / mode / file).read_text(encoding="ascii")
                    for case in (data1, data2)
                ]
                require(
                    x.count(f"Timestep,{old};") == 1
                    and x.replace(f"Timestep,{old};", "Timestep,60;") == y,
                    "Change outside zone timestep",
                )
        output[mode] = replay(root, mode, reference)
    return trials, output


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
    if "sizing" in data:
        import check_emitter

        expected = check_emitter.options(brief, zones, study, body)
    elif data["targets"]:
        require(
            "fallback_supply_c" not in policy
            and "Water emitter at the room condition" not in body,
            "Missing water sizing",
        )
    require(
        expected == [(t["zone"], t["option"]) for t in data["trials"]],
        "Candidate population",
    )
    extra, refined = paired(root, study, body)
    all_trials = data["trials"] + extra
    require(
        body.count("No emitter is installed.") == len(all_trials), "Water disclosure"
    )
    require(
        [t["index"] for t in all_trials]
        == [i for i, v in enumerate(study["attempts"]) if "radiant" in v],
        "Missing water decision",
    )
    checks = {}
    for trial in all_trials:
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
            before = refined[mode] if "original" in trial else installed[mode]
            result = replay(root, mode, i)
            wr = trial["results"][mode]
            path = root / "Control" / str(i) / mode
            with closing(
                sqlite3.connect(
                    (path / "eplusout.sql").resolve().as_uri() + "?mode=ro", uri=True
                )
            ) as db:
                q = water(db, zones[key], policy, trial["option"], wr)
                if "sizing" in data:
                    q["output"] = check_emitter.verify(
                        db, slot["radiant"], wr["output"], body, i, tag
                    )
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
            for zone, z in result["rooms"].items():
                prior = before["rooms"][zone]
                for field, prev, now in zip(
                    ("comfort", "sensitivity"),
                    prior["inside_h"],
                    z["inside_h"],
                    strict=True,
                ):
                    if now < prev:
                        require(
                            not trial["comparison_pass"]
                            and f"{mode} {zone} {field}" in slot["reasons"],
                            "Comfort loss omitted",
                        )
                if z["unmet_h"] > prior["unmet_h"] + 1e-6:
                    require(
                        not trial["comparison_pass"]
                        and f"{mode} {zone} unmet hours" in slot["reasons"],
                        "Extra unmet time omitted",
                    )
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
