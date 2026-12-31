"""Compare service bays with the same equipment, duct lengths and operating point."""

from collections import Counter
from functools import lru_cache
import math

import numpy as np

from bsa.field import spaces
from bsa import air_coverage
from . import facade, geometry, joint, layout, reach, wind

MODES = ("base", "near_rating")
COUNTS = ("component_hours", "cooling_hours", "heating_hours", "opposing_hours")
TITLE = "Outdoor equipment siting"
REASONS = {
    "incomplete_weather": "Incomplete station data prevent a full year comparison.",
    "service_review": "The initial service or sound check needs review before any change of position.",
    "no_improvement": "No eligible room move reduced exposure while preserving air and service performance.",
    "receiver_or_clearance": "Room options failed the combined sound or installation clearance check.",
    "ventilation": "Retained the installation to protect outdoor air routes and the total window sound bound.",
    "moved": "The selected positions reduce exposure without raising the highest combined window level.",
}


def eligible(m, b):
    cfg = b.get("split", {})
    return bool(
        m.get("units") == wind.AXES
        and m.get("mounts")
        and len(m.get("receivers", {})) == 1
        and cfg.get("setout_tolerance_m")
        and cfg.get("all_storeys")
    )


def check_seed(plan):
    # Geometry, catalogue compatibility and source hashes are rechecked by the
    # issue path. No precomputed checks or edited capacities can ride along.
    required = {"key", "mount", "span_m", "depth_m", "sense", "indoor", "outdoor"}
    if (
        not isinstance(plan, dict)
        or set(plan) != {"building", "input_sha256", "construction_approved", "choices"}
        or plan["construction_approved"] is not False
        or not isinstance(plan["choices"], list)
        or not plan["choices"]
        or any(
            not isinstance(c, dict)
            or not required <= c.keys() <= required | {"setback_m", "terminal"}
            or any(
                type(c[k]) not in (float, int) or not math.isfinite(c[k])
                for k in ("span_m", "depth_m", "setback_m")
                if k in c
            )
            for c in plan["choices"]
        )
    ):
        raise ValueError(
            "Use only source identity, status and split choices as a siting seed"
        )


def count(result):
    return {field: result[field] for field in COUNTS}


def direction(slot):
    u, v = slot["along"]
    return math.degrees(math.atan2(v, -u)) % 360


def protects(before, after):
    return after["base"]["component_hours"] < before["base"]["component_hours"] and all(
        after[m][k] <= before[m][k] for m in MODES for k in COUNTS
    )


def reject(prior, trial):
    if not trial["ok"]:
        return "service"
    old = prior["row"]
    new = trial["row"]
    if any(new[k] != old[k] for k in ("indoor", "outdoor", "q_lps", "diameter_mm")):
        return "equipment"
    # A pass gained at high speed must not pay for a failure at low speed.
    taps = new.get("speed_checks", [])
    original = old.get("speed_checks", [])
    if len(taps) != len(original) or any(
        a["q_lps"] != c["q_lps"]
        or (a["status"] == "pass" and c["status"] != "pass")
        or c.get("coverage", 0) + 1e-9 < a.get("coverage", 0)
        for a, c in zip(original, taps, strict=True)
    ):
        return "outlet"
    duty = new.get("low_duty", {})
    baseline = old.get("low_duty", {})
    if reach.network_miss(trial) > reach.network_miss(prior) or any(
        k in baseline and (k not in duty or duty[k] + 1e-9 < baseline[k])
        for k in ("clean", "loaded")
    ):
        return "low_duty"
    if any(
        new["stress"][k] + 1e-9 < old["stress"][k]
        for k in ("clean", "loaded", "low")
        if k in old["stress"]
    ):
        return "coverage"
    if any(
        new["services"][block][k] > old["services"][block][k] + 1e-7
        for block, k in (
            ("refrigerant", "liquid_m"),
            ("refrigerant", "gas_m"),
            ("condensate", "plan_m"),
        )
    ):
        return "pipe"
    if abs(new["services"]["air"]["fan_pa"] - old["services"]["air"]["fan_pa"]) > 1e-7:
        return "pressure"
    return None


def select(groups, b, *, excluded=()):
    original = [g[0] for g in groups]
    before = layout.floor_result(original, b)
    if before["failed"]:
        return original, dict(status="service_review", worst_dba=before["worst_dba"])
    best = original
    status = "no_improvement"
    if any(len(g) > 1 for g in groups):
        limit = min(b["split"]["window_dba"], before["worst_dba"] + 1e-7)
        best, _ = joint.choose(groups, limit, minimize_wind=True, excluded=excluded)
        status = (
            "moved"
            if any(q is not ref for q, ref in zip(best, original, strict=True))
            else "receiver_or_clearance"
        )
    after = layout.floor_result(best, b)
    if after["failed"] or after["worst_dba"] > before["worst_dba"] + 1e-7:
        raise ValueError("Outdoor search changed the noise limit")
    return best, dict(
        status=status, worst_dba=before["worst_dba"], selected_dba=after["worst_dba"]
    )


def option_group(z, original, b, slots, scene, windows, at, fixed, builders=None):
    key = z["key"]
    sight = air_coverage.SightGrid(spaces.polygon(z))

    def build(choice):
        slot = slots[choice["mount"]]
        item = layout.select(
            z, b, slot, choice, scene, windows, sight=sight, trace=builders is not None
        )
        item["wind"] = at(key, direction(slot))
        item["component_hours"] = item["wind"]["base"]["component_hours"]
        return item

    incumbent = build(original)
    group = [incumbent]
    rejected = Counter()
    if not fixed and incumbent["ok"]:
        for i, slot in enumerate(slots):
            if not protects(incumbent["wind"], at(key, direction(slot))):
                rejected["exposure"] += 1
                continue
            for sense in (1, -1):
                try:
                    trial = build(dict(original, mount=i, sense=sense))
                except ValueError:
                    rejected["installation"] += 1
                    continue
                why = reject(incumbent, trial)
                if why:
                    rejected[why] += 1
                else:
                    group.append(trial)
    if builders is not None and len(group) > 1:
        builders[key] = build
    return group, dict(
        fixed=fixed, alternatives=len(group) - 1, rejected=dict(rejected)
    )


def search(m, b, plan, profiles, *, coordinated=True):
    zones = m["zones"]
    sectors = {}
    if "parallel_service" in b["split"]:
        from . import service_zones

        sectors = {
            q["zone"]["key"]: q for q in service_zones.mapping(zones, b, plan["choices"])
        }
        zones = [part["zone"] for part in sectors.values()]
    els = spaces.parse(m)
    survey = facade.Survey(els, m.get("facade_context"))
    originals = {c["key"]: c for c in plan["choices"]}
    if len(originals) != len(zones) or set(originals) != {z["key"] for z in zones}:
        raise ValueError("Check wind design scope")
    revision = plan.get("revision", {})
    changes = revision.get("circuits", revision.get("rooms", {}))

    @lru_cache(maxsize=None)
    def at(key, azimuth):
        parent = sectors[key]["parent"]["key"] if sectors else key
        return {
            mode: count(wind.compare(azimuth, *profiles[mode][parent]))
            for mode in MODES
        }

    groups = []
    builders = {} if coordinated else None
    evidence = {}
    for z in zones:
        key = z["key"]
        edit = changes.get(key, {})
        fixed = bool(
            edit.get("retained") or edit.get("terminal_only") or edit.get("duty_before")
        )
        scene = dict(geometry.geo(els[z["floor"]]), survey=survey)
        if sectors:
            service_zones.bind(scene, z, sectors[key], b)
        group, info = option_group(
            z,
            originals[key],
            b,
            m["mounts"][z.get("zone_key", key)],
            scene,
            next(iter(m["receivers"].values())),
            at,
            fixed,
            builders,
        )
        evidence[key] = info
        groups.append(group)
    from . import wind_fit

    if coordinated:
        chosen, summary = wind_fit.coordinate(
            m, b, plan, groups, builders, select, reject
        )
    else:
        chosen, summary = select(groups, b)
    if (
        not coordinated
        and "balanced_ventilation" in plan
        and summary["status"] == "moved"
    ):
        try:
            wind_fit.ventilation(m, b, plan, chosen)
        except ValueError as exc:
            chosen = [group[0] for group in groups]
            summary.update(
                status="ventilation",
                selected_dba=summary["worst_dba"],
                rejected_layout=str(exc),
            )
    for i, group in zip(chosen, groups, strict=True):
        base = group[0]
        note = evidence[i["row"]["key"]]
        note.update(
            moved=base["choice"] != i["choice"],
            original_deg=direction(base["route"]["slot"]),
            selected_deg=direction(i["route"]["slot"]),
            original=base["wind"],
            selected=i["wind"],
        )
    result = dict(**summary, rooms=evidence, site_verified=False)
    return [i["choice"] for i in chosen], result


def observations(folder, report, b, keys):
    if report["weather_sha256"] != b["simulation"]["epw_sha256"]:
        raise ValueError("Recheck weather before siting equipment")
    result = {}
    for mode in MODES:
        season = folder / mode
        weather = wind.station(season / "climate.epw", b)
        if not np.isfinite(weather).all():
            return None
        masks = wind.duties(season / "eplusout.sql", report[mode], keys)
        result[mode] = {k: (weather, *hours) for k, hours in masks.items()}
    return result


def study(m, b, plan, folder, report, *, coordinated=True):
    if not eligible(m, b):
        raise ValueError(
            "Check axes, installation allowance and receiver coverage before siting"
        )
    profiles = observations(
        folder,
        report,
        b,
        list(dict.fromkeys(c.get("zone_key", c["key"]) for c in plan["choices"])),
    )
    if profiles is None:
        choices = plan["choices"]
        result = dict(status="incomplete_weather", site_verified=False)
    else:
        choices, result = search(m, b, plan, profiles, coordinated=coordinated)
    if result["status"] != "moved" and "rooms" in plan:
        return plan, result
    _, rows, routes, by_floor = layout.resolve(m, b, choices)
    update = dict(plan, choices=choices, rooms=rows, floors=by_floor)
    if "outlet_review" in plan or "ifc_scope" in m:
        regions = m["zones"]
        if "parallel_service" in b["split"]:
            from . import service_zones

            regions = [p["zone"] for p in service_zones.mapping(regions, b, choices)]
        update["outlet_review"] = reach.study(
            regions, rows, b, network=reach.use_network(b)
        )
        if "balanced_ventilation" in b["split"]:
            from . import outdoor_air, outdoor_retention

            update["balanced_ventilation"] = outdoor_air.plan(
                m, b, regions, rows, routes, prior=outdoor_retention.history(plan)
            )
    return update, result


def verify(plan, service, b, report, folder):
    """Use native pipe bearings and the new annual results, never the proposed bearing."""
    proof = plan.get("control_study", {}).get("siting")
    if not proof or proof["status"] == "incomplete_weather":
        return
    view = service["wind"]
    levels = service["noise"]
    peak = proof.get("selected_dba", proof["worst_dba"])
    if len(levels) != 1 or not math.isclose(
        next(iter(levels.values()))["worst_dba"], peak, rel_tol=0, abs_tol=1e-5
    ):
        raise ValueError("Reopened window sound differs from siting study")
    keys = proof["rooms"].keys()
    if view.get("missing_weather_hours") != 0 or set(view["units"]) != {
        "O" + k[1:] for k in keys
    }:
        raise ValueError("Outdoor readback changed the survey scope")
    weather = wind.station(folder / "near_rating/climate.epw", b)
    zones = plan.get("service_zones", {k: k for k in keys})
    sensitivity = wind.duties(
        folder / "near_rating/eplusout.sql", report["near_rating"], set(zones.values())
    )
    for k, expected in proof["rooms"].items():
        actual = view["units"]["O" + k[1:]]
        bearing = actual["discharge_deg"]
        check = dict(
            base=count(actual),
            near_rating=count(wind.compare(bearing, weather, *sensitivity[zones[k]])),
        )
        if (
            abs(math.remainder(bearing - expected["selected_deg"], 360)) > 1e-5
            or check != expected["selected"]
        ):
            raise ValueError(
                "Reopened discharge or simulated exposure changed for " + k
            )


def fields(key, decision):
    return [
        key,
        "Fixed" if decision["fixed"] else "Moved" if decision["moved"] else "Kept",
        str(decision["alternatives"]),
        f"{decision['original_deg']:.1f}",
        f"{decision['selected_deg']:.1f}",
        *[
            str(decision[label][mode]["component_hours"])
            for mode in MODES
            for label in ("original", "selected")
        ],
    ]


def summary(proof):
    if "rooms" not in proof:
        return "Missing station wind hours. Kept the planned layout for site review."
    levels = (proof["worst_dba"], proof.get("selected_dba", proof["worst_dba"]))
    return f"Highest combined window level in dB(A)     /     Original {levels[0]:.2f}     /     Selected {levels[1]:.2f}"


def receipt(proof):
    rooms = proof.get("rooms", {})
    decision = dict(
        status=proof["status"],
        moved=sorted(k for k, v in rooms.items() if v["moved"]),
        site_verified=False,
    )
    if rooms:
        decision["peak_window_dba"] = [
            proof["worst_dba"],
            proof.get("selected_dba", proof["worst_dba"]),
        ]
        decision["component_unit_hours"] = {
            m: [
                sum(v[stage][m]["component_hours"] for v in rooms.values())
                for stage in ("original", "selected")
            ]
            for m in MODES
        }
    if "coordination" in proof:
        from . import wind_fit_report

        decision["coordination"] = wind_fit_report.counts(proof["coordination"])
    return decision


def pages(proof, page, row, txt, ink, rust, *, dedicated=False):
    rooms = sorted(proof.get("rooms", {}))
    for j in range(0, max(1, len(rooms)), 12):
        page(
            TITLE,
            "Condenser sound only. See M-301 for total sound. Station wind with primary duty P and cooling rating sensitivity R."
            if dedicated
            else "Simulated duty with station wind. P denotes the primary calculation and R the cooling rating sensitivity.",
        )
        txt(37, 102, summary(proof), 11, ink, True)
        cols = [41, 110, 182, 262, 334, 408, 497, 576, 668]
        if rooms:
            row(
                132,
                cols,
                [
                    "Room",
                    "Position",
                    "Options",
                    "From deg",
                    "To deg",
                    "P before",
                    "P after",
                    "R before",
                    "R after",
                ],
                True,
            )
        for i, key in enumerate(rooms[j : j + 12]):
            row(155 + i * 20, cols, fields(key, proof["rooms"][key]))
        for i, line in enumerate(
            [
                REASONS[proof["status"]],
                "Hours count active duty against an axial wind component of at least 5 m/s. Bearings run clockwise from true north.",
                "Options count feasible room moves before joint clearance and receiver checks. Fixed positions retain previous work.",
                "Moves must reduce primary exposure and preserve heating and cooling counts in both calculations.",
                "Equipment, fan duty and terminal type are fixed. The proposal protects coverage, pipe lengths and peak window sound.",
                "Confirm local wind and air recirculation on site. This screen cannot predict changes to capacity or energy.",
            ]
        ):
            txt(37, 415 + 21 * i, line, 10, rust if i == 5 else ink, i in (0, 5))
    from . import wind_fit_report

    wind_fit_report.pages(proof, page, row, txt, ink, rust)


def verify_report(text, proof):
    from . import wind_fit_report

    body = " ".join(text.split())
    wind_fit_report.verify(body, proof)
    rows = proof.get("rooms", {})
    n = max(1, (len(rows) + 11) // 12)
    if any(
        body.count(" ".join(label.split())) != n
        for label in (TITLE, summary(proof), REASONS[proof["status"]])
    ):
        raise ValueError("Missing outdoor siting decision")
    for k, v in rows.items():
        if body.count(" ".join(fields(k, v))) != 1:
            raise ValueError("Missing siting record for " + k)
