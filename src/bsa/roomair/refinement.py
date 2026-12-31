"""Offer a separate conditional retrofit from prior annual evidence without changing the brief."""

import json
from pathlib import Path
from bsa import workspace
from .energy import sha


def eligible(runs, config):
    base = runs["base"]
    alt = runs["alternative"]
    if (
        base["shgc"] != config["shgc"]
        or alt["shgc"] != config["variant_shgc"]
        or not 0 < alt["shgc"] < base["shgc"] < 1
        or base.get("solar_targets")
        or base["heat_c"] != alt["heat_c"]
        or set(base["zones"]) != set(alt["zones"])
        or base["hours"] != 8760
        or alt["hours"] != 8760
        or alt.get("solar_targets")
        or runs["weather_sha256"] != config["epw_sha256"]
    ):
        raise ValueError("Incompatible prior comparison")
    hits = []
    for k, current in base["zones"].items():
        choice = alt["zones"][k]
        if (
            current["comfort"]["status"] == "fail"
            and current["comfort"]["unavailable_hours"] == 0
            and choice["comfort"]["status"] == "pass"
            and choice["comfort"]["unavailable_hours"] == 0
            and current["sensitivity"]["unavailable_hours"] == 0
            and choice["sensitivity"]["unavailable_hours"] == 0
            and choice["unmet_pass"]
            and choice["sensitivity"]["fraction"] >= current["sensitivity"]["fraction"]
            and choice["unmet_cooling_h"] <= current["unmet_cooling_h"]
        ):
            hits.append(k)
    return sorted(hits)


def prior(folder, hashes, config):
    source = Path(folder)
    names = {
        "Proposal": "plan.json",
        "Annual": "energy/annual.json",
        "Readback": "reopened.json",
        "Revit": "Air.rvt",
    }
    inputs = {k: source / v for k, v in names.items()}
    if not all(workspace.allowed(p) for p in [*inputs.values(), source / "issue.json"]):
        raise ValueError("Previous project issue required")
    from bsa.plant.review_evidence import bind_previous

    issue = json.loads((source / "issue.json").read_bytes())
    bind_previous(source, issue)
    saved = issue["sha256"]
    if [saved[k] for k in ("Model", "Brief")] != hashes or any(
        sha(p) != saved[k] for k, p in inputs.items()
    ):
        raise ValueError("Previous issue mismatch")
    data = json.loads(inputs["Annual"].read_bytes())
    targets = eligible(data, config)
    if not targets:
        raise ValueError(
            "No failed room with demonstrated improvement in the solar-control comparison"
        )
    return inputs["Proposal"], targets, saved, data


def verify_replay(previous, data, config):
    """Keep the original decision evidence reproducible across the two issues."""
    for old, new in (("base", "initial"), ("alternative", "alternative")):
        first = previous[old]
        replay = data[new]
        # SQL files can embed new timestamps. Compare inputs and numerical outputs.
        for key in ("idf_sha256", "total_kwh", "meters", "zones"):
            if first[key] != replay[key]:
                raise ValueError(f"Prior {old} case did not reproduce {key}")
    if (
        eligible(
            dict(
                base=data["initial"],
                alternative=data["alternative"],
                weather_sha256=data["weather_sha256"],
            ),
            config,
        )
        != data["base"]["solar_targets"]
    ):
        raise ValueError("Replayed solar targets changed")


def compare(data):
    initial = data["initial"]
    final = data["base"]
    keys = final["solar_targets"]
    result = {}
    for k in keys:
        src = initial["zones"][k]
        dst = final["zones"][k]
        result[k] = dict(
            before=src["comfort"]["fraction"],
            after=dst["comfort"]["fraction"],
            sensitivity_before=src["sensitivity"]["fraction"],
            sensitivity_after=dst["sensitivity"]["fraction"],
            unmet_before_h=src["unmet_cooling_h"],
            unmet_after_h=dst["unmet_cooling_h"],
            meets=dst["comfort"]["status"] == "pass"
            and dst["unmet_pass"]
            and dst["sensitivity"]["fraction"] >= src["sensitivity"]["fraction"],
        )
    return dict(
        zones=result,
        change_kwh=final["total_kwh"] - initial["total_kwh"],
        all_rooms_pass=all(
            z["comfort"]["status"] == "pass" and z["unmet_pass"]
            for z in final["zones"].values()
        ),
        envelope_verified=False,
        scope="Conditional solar-control target only. Verify glazing or shading performance, visible transmission and constructability on site.",
    )
