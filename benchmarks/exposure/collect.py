"""Build the public engineering record only after visual lock and paired reveal."""

from pathlib import Path
from statistics import mean
import argparse
import hashlib
import json
import runpy


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def record(case, row, paired, frozen):
    folder = paired / case["case"]
    building = folder / "inputs/building.json"
    model = read(building)
    assert digest(building) == case["input"]
    assert digest(folder / "inputs/brief.json") == frozen["brief"]
    assert case["rooms"] == len(model["zones"]) and case["use"] == model["use"]
    assert len(model["retrofit_levels"]) == case["levels"]
    result = {
        k: v for k, v in row.items() if k not in ("details", "window_levels", "error")
    }
    result.update(
        input_sha256=digest(building),
        use=model["use"],
        site=model["site"],
        levels=model["retrofit_levels"],
        floors=len({e["floor"] for e in model["elements"]}),
        areas=sum(q["category"] == "area" for q in model["elements"]),
        rooms=[],
    )
    issued = folder / (row["slot"] + "-issue")
    completed = row["delivery"]["completed"]
    if completed:
        doc = read(issued / "issue.json")
        ids = doc["sha256"]
        annual = read(issued / "energy/annual.json")["base"]
        svc = read(issued / "services.json")
        noise = next(iter(svc["noise"].values()))
        if noise.get("whole_window"):
            result.update(sample_peak_dba=noise["sample_peak_dba"])
        for label, filename in (
            ("Services", "services.json"),
            ("Annual", "energy/annual.json"),
            ("BCF", "Coordination/Coordination.bcf"),
            ("Traverse", "field-template.json"),
            ("Logger map", "logger-map.json"),
            ("Proposal", "plan.json"),
        ):
            assert ids[label] == digest(issued / filename)
        assert (
            ids["Proposal"] == row["plan_sha256"] and not doc["construction_approved"]
        )
        assert annual["hours"] == 8760
        result.update(
            services_sha256=ids["Services"],
            annual_sha256=ids["Annual"],
            bcf_sha256=ids["BCF"],
            energy_kwh=annual["total_kwh"],
            hvac_kwh=annual["hvac_kwh"],
            window_count=len(noise["receivers"]),
            critical=noise["critical"],
            sensitivity_dba=noise["doubled_directivity_dba"],
            coverage_review=doc["coordination"]["coverage"],
            field_template=ids["Traverse"],
            logger_map=ids["Logger map"],
            revit_exit=doc["revit_exit"],
            area_m2=annual["area_m2"],
            meter_hours=annual["hours"],
        )
    for zone in model["zones"]:
        key = zone["key"]
        if key not in row.get("details", {}):
            continue
        q = row["details"][key]
        part = dict(
            key=key,
            kind=zone["kind"],
            floor=zone["floor"],
            area_m2=zone["net_area_m2"],
            clean=q["worst_clean"],
            filtered=q["worst_filtered"],
            far_m=q["worst_distance_m"],
            nominal_clean=q["clean"],
            nominal_filtered=q["filtered"],
            nominal_far_m=q["far_m"],
            loaded_t50_m=q["t50_loaded_m"],
        )
        if "worst_low" in q:
            part.update(
                terminal=q["terminal"], low=q["worst_low"], low_trials=q["low_trials"]
            )
        if "low_fan" in q:
            part.update(low_fan=q["low_fan"], rated_low=q["rated_low"])
        for k in (
            "indoor",
            "pair",
            "length_m",
            "run_m",
            "score",
            "setback_m",
            "lps",
            "loaded_lps",
            "trim_pa",
        ):
            part[k] = q[k]
        if completed:
            r = svc["rooms"][key]
            z = annual["zones"][key]
            air, water = r["air"], r["condensate"]
            part.update(
                offsets=r["stress"]["trials"],
                fan_pa=air["fan_pa"],
                nominal_t50_m=air["t50_m"],
                drain_lph=water["peak_lph"],
                drain_capacity_lph=water["capacity_lph"],
                fall_mm=water["fall_mm"],
                charge_kg=r["refrigerant"]["charge_kg"],
                nc_upper=air["terminal_nc_upper"],
                comfort=z["comfort"]["status"],
                comfort_fraction=z["comfort"]["fraction"],
                sensitivity=z["sensitivity"]["status"],
                unmet_h=z["unmet_heating_h"] + z["unmet_cooling_h"],
                humidity_outside_30_70_h=z["awake_rh_outside_30_70_h"],
            )
        result["rooms"].append(part)
    if row["passed"]:
        assert (
            abs(
                row["quality"]
                - (
                    mean(p["score"] for p in result["rooms"])
                    + min(20, 55 - row["worst_dba"])
                )
            )
            < 1e-6
        )
    return result


def collect(root, gate):
    paired = root / "paired"
    raw = read(root / "results.json")
    assert raw["visual"] == read(paired / "visual.json")
    frozen = raw["frozen"]
    assert frozen == read(paired / "frozen.json") and frozen["study"] in (
        "exposure",
        "operating",
        "low-speed",
    )
    cases = {c["case"]: c for c in frozen["cases"]}
    setup = read(root / "clean/clean-release.json")
    keys = (
        "archive_sha256",
        "command",
        "exit_code",
        "prior_tools_on_path",
        "empty_roaming_and_local_profiles",
        "uses_installed_licensed_autodesk_hosts",
        "rooms",
        "sheets",
        "members",
        "revit_exit_codes",
        "fresh_bridge_sha256",
    )
    data = dict(
        frozen=frozen,
        candidate=read(root / "candidate.json"),
        tools=read(root / "tools.json"),
        setup={
            **{k: setup[k] for k in keys},
            "plots": read(root / "installer-plots.json"),
        },
        submissions=[
            record(cases[r["case"]], r, paired, frozen) for r in raw["results"]
        ],
        visual=raw["visual"],
        scope="Selected perimeter rooms. No field acceptance or building-wide certification.",
        construction_approved=False,
    )
    data["gate"] = gate(data)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    a = parser.parse_args()
    gate = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "split-system/verify_evidence.py")
    )["gate"]
    data = collect(a.root, gate)
    with a.output.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    print(data["gate"])
