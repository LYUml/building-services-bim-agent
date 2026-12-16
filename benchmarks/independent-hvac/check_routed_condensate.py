"""Review native intake taps, simulated condensate and independently traced branches."""

import math
import numpy as np

from parity import require
from check_shared_annual import close


def service_scope(spec, source, trace):
    """Report the full split verdict even in a drain-only intake exercise."""
    vent = spec.get("ventilation", {})
    if "intake_drain" not in vent:
        require(trace["status"] == "pass", "Reopened service graph")
        return {}
    intake = {c["unit"] for c in source["circuits"].values() if c["system"] == "OA"}
    paired = vent.get("intake_dx", {})
    missing = {tag for tag in intake if "dx" not in source["services"][tag]}
    require(
        len(intake) == len(set(vent["rooms"]))
        and intake
        and len(intake) - len(missing) == len(paired)
        and trace["status"] == ("fail" if missing else "pass")
        and not trace["pending"]
        and sorted((e["mark"], e["reason"]) for e in trace["errors"])
        == sorted((tag, "incomplete split services") for tag in missing),
        "Unexpected service fault or missing intake split finding",
    )
    for tag in intake:
        group = source["services"][tag]
        lines = [r for r in trace["lines"] if r["unit"] == tag]
        required = {"drain"}
        if tag not in missing:
            required.add("dx")
            pair = group["dx"]
            require(pair["passage"]["room"] in paired, "Unapproved intake condenser")
            for code, name in [("L", "Liquid"), ("G", "Gas")]:
                found = [r for r in lines if r["mark"] == pair[code]["mark"]]
                require(
                    len(found) == 1
                    and name in found[0]["service"]
                    and found[0]["end"] == pair["target"],
                    "Refrigerant branch " + tag,
                )
                lines.remove(found[0])
        require(
            set(group) == required
            and sorted(
                c["system"] for c in source["circuits"].values() if c["unit"] == tag
            )
            == ["OA", "S"]
            and len(lines) == 1
            and "Condensate" in lines[0]["service"]
            and lines[0]["mark"] == group["drain"]["C"]["mark"]
            and lines[0]["end"] == group["drain"]["target"],
            "Intake requires a dedicated gravity route at " + tag,
        )
    return dict(full_split_review=dict(status=trace["status"], errors=trace["errors"]))


def tap(spec, key, source, plan, elements):
    cfg = spec["ventilation"]
    reference = cfg["intake_drain"]
    study = plan["room_layout"]
    inlet = study["issued"][key]["ventilation"]["intake"]
    tag = inlet["unit"]
    record = study["rooms"][key]["intake_tap"]
    request = reference["C"]
    chosen = record["offset_m"]
    require(
        chosen in request["offsets_m"]
        and [v["offset_m"] for v in record["rejected"]]
        == request["offsets_m"][: request["offsets_m"].index(chosen)]
        and all(v["reason"] for v in record["rejected"]),
        "Unapproved intake outlet " + tag,
    )
    group = source["services"][tag]
    g = group["drain"]
    line = g["C"]
    mark = line["mark"]
    node = source["nodes"][tag]
    x, y, z = elements[tag]["origin_m"]
    a, b = elements[mark]["axis_m"]
    (outlet,) = [
        p
        for p in elements[tag]["connectors"]
        if p["domain"] == "DomainPiping" and p["assigned_direction"] == "Out"
    ]
    c = math.cos(node["angle"])
    s = math.sin(node["angle"])
    duty = max(
        [cfg["intake"]["cooling_w"]]
        + [
            v["cooling_w"]
            for v in spec.get("simulation", {})
            .get("intake_coils", {})
            .get("options", [])
        ]
    )
    exposed = study["rooms"][key]["thermal"]["envelope"]["faces"]
    walls = {
        v["wall"]
        for v in exposed
        if v["opposite"] == "EXTERNAL"
        and v["role"] == "exposed"
        and v["mark"] == inlet["wall"]
    }
    require(
        group.keys()
        == ({"drain", "dx"} if key in cfg.get("intake_dx", {}) else {"drain"})
        and outlet["direction"] == outlet["assigned_direction"] == "Out"
        and math.dist(outlet["origin_m"], a) < 1e-5
        and walls == {g["passage"]["wall_guid"]}
        and g["passage"]["room"] == key
        and close(g["cooling_kw_th"] * 1000, duty)
        and {
            k: v
            for k, v in g.items()
            if k not in ("target", "passage", "cooling_kw_th", "C")
        }
        == {k: v for k, v in reference.items() if k != "C"}
        and all(
            line[k] == request[k]
            for k in ("nominal_mm", "bore_mm", "od_mm", "insulation_mm")
        )
        and close((a[0] - x) * c + (a[1] - y) * s, chosen)
        and close((a[1] - y) * c - (a[0] - x) * s, -cfg["intake"]["size"][1] / 2)
        and close(a[2] - z, request.get("height_offset_m", 0))
        and close((b[0] - a[0]) * c + (b[1] - a[1]) * s, 0)
        and (b[1] - a[1]) * c - (b[0] - a[0]) * s < 0
        and inlet["drain"] == dict(target=g["target"], mark=mark, offset_m=chosen)
        and any(
            q.get("pipe") == "C"
            and q["duct"] == mark
            and q["room"] == key
            and q["wall"] == inlet["wall"]
            for level in plan["levels"]
            for q in level["air_openings"]
        ),
        "Intake drain, wall or peak duty " + tag,
    )
    return inlet["drain"]


def verify(data, con, values, on, code, source, drains, fields):
    if "wet_without_drain" not in data:
        require(
            not any(k == "EMS" and v.endswith("Water") for k, v in values),
            "Missing drainage result",
        )
        return
    maxima = dict(
        con.execute("""SELECT d.Name,x.MaxValue FROM ReportExtendedData x JOIN ReportData r USING(ReportDataIndex)
      JOIN ReportDataDictionary d USING(ReportDataDictionaryIndex)
      WHERE d.KeyValue='EMS' AND d.ReportingFrequency='Run Period' AND d.Units='kg/s'""")
    )
    missing = []
    for room, res in data["rooms"].items():
        zone = res["zone"]
        (program,) = [
            row
            for row in code.splitlines()
            if row.startswith("EnergyManagementSystem:Program," + zone + "Control,")
        ]
        count = len(res["units"]) - ("Exhaust" in res["units"])
        require(
            program.count("SET WaterMass = Mass * (Win - Wout)") == count
            and program.count("SET VaporCorrection = WaterMass * 1860 * Tout") == count,
            "Water balance equation " + room,
        )
        for stream, unit in res["units"].items():
            if stream == "Exhaust":
                continue
            tag = unit["tag"]
            label = zone + " " + stream
            rate = values["EMS", label + "Water"]
            peak = maxima[label + "Water"]
            energy = values["EMS", label + "Latent"]
            shift = values["EMS", label + "VaporCorrection"]
            wet = unit["condensate"]
            require(
                0 <= rate.min() <= rate.max() <= peak + 1e-10
                and not np.any(rate[~on])
                and close(energy, 2501000 * rate + shift, 1e-5)
                and close(wet["kg"], rate.sum() * 3600)
                and close(wet["peak_kg_h"], peak * 3600),
                "Condensate production " + tag,
            )
            line = source.get("services", {}).get(tag, {}).get("drain")
            expected = [room, tag, f"{rate.sum() * 3600:.3f}", f"{peak * 3600:.4f}"]
            if line:
                mark = line["C"]["mark"]
                branch = drains[mark]
                record = unit["drain"]
                demand = peak * 3600000 / line["density_kg_m3"]
                require(
                    wet["connected"]
                    and close(wet["peak_lph"], demand)
                    and record["mark"] == mark
                    and record["target"] == line["target"]
                    and close(record["density_kg_m3"], line["density_kg_m3"])
                    and close(record["duty_lph"], branch["design_lph"])
                    and close(record["half_full_lph"], branch["available_lph"], 1e-4)
                    and demand <= branch["design_lph"] + 1e-6
                    and demand <= branch["available_lph"] + 1e-6,
                    "Native drain duty " + tag,
                )
                expected.extend(
                    [
                        mark,
                        line["target"],
                        f"{demand:.4f}",
                        f"{branch['design_lph']:.3f}",
                        f"{branch['available_lph']:.2f}",
                    ]
                )
            else:
                require(
                    not wet["connected"]
                    and "drain" not in unit
                    and "peak_lph" not in wet,
                    "Unmodelled drain " + tag,
                )
                if peak > 0:
                    missing.append(tag)
                expected.extend(
                    ["Missing" if peak > 0 else "Review", "-", "-", "-", "-"]
                )
            if fields:
                require(
                    any(
                        fields[i : i + len(expected)] == expected
                        for i, t in enumerate(fields)
                        if t == room
                    ),
                    "Condensate table " + tag,
                )
    require(sorted(missing) == data["wet_without_drain"], "Omitted wet coil")
