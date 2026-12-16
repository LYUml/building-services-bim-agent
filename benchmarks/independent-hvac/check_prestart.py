"""Read-only KIT development regression for the selected wet bypass sequence."""

import argparse
import json
from pathlib import Path

import ezdxf
import numpy as np
from pypdf import PdfReader

from check_program import read, require, sha
from check_shared_annual import calculate, close
import check_shared_dx
import check_service_revision
import check_bank_weather


def energy(root, plan, watts):
    [fan] = [u["separate_fan_w"] for u in plan["banks"] if "separate_fan_w" in u]
    require(close(fan, watts, 1e-5), "separate fan duty")
    meter, coils = {}, {}
    checked = calculate(
        root,
        plan,
        hourly=meter,
        dispatch=coils,
        resistance_reheat=True,
        ventilation_w=fan,
    )
    q = read(root / "balance.json")
    demand = np.asarray(meter["hvac_electric_kwh"])
    i = int(demand.argmax())
    require(
        not checked["failed"]
        and close(demand[i], q["hvac_peak_hour_kw"], 1e-7)
        and q["status"] == "pass"
        and q["zone_steps"] == 12,
        "hourly electrical balance",
    )

    def key(part):
        return {k: float(coils[k + " " + part][i] / 1000) for k in q["systems"]}

    return (
        dict(
            peak_kw=float(demand[i]),
            kwh=float(demand.sum()),
            hour_index=i + 1,
            hour_end=i % 24 + 1,
            cooling_kw_th=key("Cooling"),
            reheat_kw=key("Reheat"),
        ),
        q,
        coils,
        meter["zones"],
    )


def trace(key, coils, rule, outcome):
    active = coils[key + " Prestart"]
    limited = coils[key + " Limited"]
    failed = coils[key + " PrestartFault"]
    w = coils[key + " Humidity"]
    clock = np.arange(8760) % 24 + 1
    require(
        active.shape == limited.shape == failed.shape == w.shape == clock.shape
        and np.all((0 <= active) & (active <= limited + 1e-8) & (limited <= 1 + 1e-8))
        and np.all(active[clock != rule["hour_end"]] == 0)
        and np.all(failed == 0),
        "invalid bypass hour or control error " + key,
    )
    evidence = dict(
        **rule,
        duration_h=float(active.sum()),
        fault_h=0.0,
        hours_touched=int((active > 0).sum()),
        start_max_w=float(w[clock == rule["hour_end"]].max()),
        occupied_max_w=float(w[(clock >= 9) & (clock <= 17)].max()),
    )
    require(
        evidence == outcome
        and max(evidence["start_max_w"], evidence["occupied_max_w"])
        <= rule["limit_w"] + 1e-8,
        "control readback " + key,
    )
    return evidence


def protected(zones, series):
    a, b, c = zones
    require(a.keys() == b.keys() == c.keys(), "room coverage")
    changes = {}
    for k, v in a.items():
        u, t = b[k], c[k]
        require(
            all(
                v[f] == u[f] == t[f]
                for f in ("unit", "trim_w", "people", "outdoor_lps")
            )
            and v["supply_lps"] == u["supply_lps"]
            and close(t["supply_lps"], u["supply_lps"], 1e-7)
            and v["min_on_lps"] == u["min_on_lps"]
            and close(t["min_on_lps"], u["min_on_lps"], 1e-4)
            and all(
                v[s]["inside_hours"] <= u[s]["inside_hours"] == t[s]["inside_hours"]
                for s in ("comfort", "sensitivity")
            )
            and all(
                abs(u[f] - t[f]) < 1e-6 and u[f] <= v[f] + 1e-6
                for f in ("heat_unmet_h", "cool_unmet_h")
            ),
            "changed occupied duty " + k,
        )
        observed = {}
        for name, label in (("db_c", "max_c"), ("rh_pct", "max_rh_points")):
            x, y, z = [np.array(d[k][name]).reshape(365, 24)[:, 8:17] for d in series]
            observed[label] = float(np.abs(x - y).max())
            require(
                observed[label] <= 0.01 and np.abs(x - z).max() <= 0.01,
                "occupied change " + k,
            )
        changes[k] = observed
    return changes


def remarks(rooms, source, expected):
    found = {}
    for item in rooms:
        if item["kind"] != "Room":
            continue
        k = item["number"]
        require(
            k not in found and "remarks" in item, "missing independent room read " + k
        )
        found[k] = item["remarks"].split(" || ")
    require(expected and expected.keys() <= found.keys(), "control inventory")
    for k, seq in expected.items():
        require(
            source.get(k, "").endswith(seq) and found[k].count(source[k]) == 1,
            "missing room setting " + k,
        )
    require(
        {
            k
            for k, lines in found.items()
            if any("wet bypass with reheat" in s for s in lines)
        }
        == expected.keys(),
        "unexpected room setting",
    )


def legend(root, capture, note):
    issue = read(root / "issue.json")
    [record] = [
        r
        for r in read(capture / "reopen.json")["sheets"]
        if r["sha256"] == issue["sha256"]["M-601"]
    ]
    path = (capture / record["export"]).resolve()
    require(
        path.is_relative_to(capture.resolve()) and sha(path) == record["export_sha256"],
        "M-601 export",
    )
    notes = [
        e.dxf.text
        for e in ezdxf.readfile(path).modelspace().query("TEXT")
        if e.dxf.layer == "H-NOTE"
    ]
    require(notes.count(note) == 1, "missing M-601 first-hour control")


def audit(ifc, brief, root, capture, digest, *, room_capture=None):
    dx = check_shared_dx.audit(ifc, brief, root, capture, digest, published=True)
    services = check_service_revision.audit(
        ifc, root, capture_dir=capture, published_sha256=digest
    )
    live = read(root / "performance.json")
    study = root / "study"
    task = read(brief)
    sim = task["simulation"]
    air = task["shared_alternative"]["shared_air"]
    time = min(sim["operating_hours"])
    rule = dict(policy="first_hour_wet_bypass", hour_end=time, limit_w=air["room_w"])
    require(
        sim["operating_hours"] == list(range(6, 19))
        and sim["awake_hours"] == list(range(9, 18))
        and sim["base_cooling_cop"] == 3
        and sim["base_heating_cop"] == 2.75
        and air["coil_bypass"] is True
        and "heat_rejection" in air,
        "KIT comparison inputs",
    )
    log = read(study / "comparison.json")
    info = log["prestart_study"]
    issue = read(root / "issue.json")
    control, design = check_bank_weather.handoff(root, log)
    require(
        sha(study / "comparison.json") == issue["comparison_sha256"]
        and log == live["comparison"]
        and info["rule"] == rule
        and not info["holds"]
        and info["status"] == "selected"
        and log["selected"] == issue["selected"]
        and control == "prestart",
        "selection",
    )
    parent = info["parent"]
    require(
        parent in log["attempts"] and parent.isalnum() and parent != "prestart",
        "parent label",
    )
    designs = []
    for name in (parent, "prestart"):
        path = study / (name + ".json")
        require(sha(path) == log["attempts"][name]["proposal"], "proposal " + name)
        designs.append(read(path))
    first, last = designs
    require(last == design, "issued source")
    watts = live["separate_exhaust"]["clean_w"]
    require(close(watts, dx["separate_fans_w"], 1e-5), "additional fans")
    data = [
        energy(study / parent, first, watts),
        energy(study / "prestart", last, watts),
        energy(root / "annual", live, watts),
    ]
    (old, a, _, _), (new, b, test, _), (reopened, c, actual, _) = data
    require(
        old["hour_end"] == time
        and old["peak_kw"] - new["peak_kw"] >= max(0.1, old["peak_kw"] / 100)
        and new["kwh"] <= old["kwh"]
        and c == live["annual"]
        and close(new["peak_kw"], reopened["peak_kw"], 0.001)
        and close(new["kwh"], reopened["kwh"], 0.1)
        and c["systems"].keys() == a["systems"].keys() == b["systems"].keys()
        and protected([a["zones"], b["zones"], c["zones"]], [s for *_, s in data])
        == info["occupied"],
        "peak or service protection",
    )
    text = " ".join(
        " ".join(t.extract_text().split())
        for t in PdfReader(root / "Performance.pdf").pages
    )
    exposure = {}
    if "intake_study" in log or "weather_review" in live:
        exposure = check_bank_weather.audit(root, capture, task, live, actual, text)
        result, _, coil_test, _ = energy(
            study / "intake", read(root / "plan.json"), watts
        )
        require(
            result == new
            and coil_test.keys() == test.keys()
            and all(np.array_equal(test[k], coil_test[k]) for k in test),
            "changed coil history after make-up relocation",
        )
    require(
        "Preconditioning and peak electricity" in text
        and f"Reopened model / {reopened['peak_kw']:.4f} kW peak hourly mean / {reopened['kwh']:.3f} kWh HVAC electricity"
        in text,
        "final demand",
    )
    for label, r, name in [(parent, old, "before"), ("Trial", new, "trial")]:
        require(
            all(
                close(info[name][k], r[k], 1e-7)
                for k in ("peak_kw", "kwh", "hour_index", "hour_end")
            )
            and all(info[name][k] == r[k] for k in ("cooling_kw_th", "reheat_kw"))
            and f"{label} {r['hour_index']} {r['peak_kw']:.4f} {r['kwh']:.3f} {sum(r['cooling_kw_th'].values()):.3f} {sum(r['reheat_kw'].values()):.3f}"
            in text,
            "peak table " + name,
        )
    expected = {}
    units = {}
    for unit in first["banks"]:
        k = "AH" + unit["tag"]
        require(
            "prestart" not in unit
            and b["systems"][k]["peak_drain_kg_h"]
            <= a["systems"][k]["peak_drain_kg_h"] + 1e-6,
            "drain regression " + k,
        )
        if min(old["cooling_kw_th"][k], old["reheat_kw"][k]) <= 0:
            continue
        unit["prestart"] = rule
        t = trace(k, test, rule, b["systems"][k]["prestart"])
        u = trace(k, actual, rule, c["systems"][k]["prestart"])
        require(
            t == info["dispatch"][k]
            and close(t["duration_h"], u["duration_h"], 0.0001)
            and t["hours_touched"] == u["hours_touched"]
            and f"{k} {t['hours_touched']} {t['duration_h']:.3f} 0.0000 {1000 * t['start_max_w']:.3f} {1000 * t['occupied_max_w']:.3f} {u['duration_h']:.3f}"
            in text,
            "reported dispatch " + k,
        )
        units[k] = u
        for zone in unit["rooms"]:
            expected[zone] = (
                f"Control {k} {time - 1:02d}-{time:02d} wet bypass with reheat / supply limit {rule['limit_w'] * 1000:.3f} g/kg"
            )
    require(
        first == last
        and units.keys() == info["dispatch"].keys()
        and any(t["duration_h"] for t in units.values()),
        "unchanged design and active units",
    )
    legend(
        root,
        capture,
        f"{', '.join(sorted(units))}   {time - 1:02d}-{time:02d} wet bypass with reheat   {rule['limit_w'] * 1000:.3f} g/kg max",
    )
    folder = room_capture or capture
    native = read(folder / "reopen.json")["model"]
    require(
        native["sha256"] == sha(root / "Air.rvt")
        and native["capture_sha256"] == sha(folder / "services.json")
        and native["warnings"] == native["revit_exit_code"] == 0,
        "independent room read identity",
    )
    remarks(
        read(folder / "services.json")["enclosures"],
        read(root / "reopened.json")["survey"]["control"],
        expected,
    )
    return dict(
        manifest=digest,
        **({"weather_review": exposure} if exposure else {}),
        coils=units,
        room_controls=len(expected),
        ports=dx["ports"],
        flow_cells=services["register_cells"],
        loaded_margin_pa=services["loaded_margin_pa"],
        before=old,
        trial=new,
        delivered=reopened,
        worst_unmet_h=c["worst_unmet_h"],
        comfort=c["min_comfort"],
        sensitivity=c["min_sensitivity"],
        measured=False,
        approval=False,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for field in ("ifc", "brief", "root", "capture"):
        p.add_argument(field, type=Path)
    p.add_argument("digest")
    p.add_argument("--room-capture", type=Path)
    args = p.parse_args()
    print(json.dumps(audit(**vars(args)), indent=2, allow_nan=False))
