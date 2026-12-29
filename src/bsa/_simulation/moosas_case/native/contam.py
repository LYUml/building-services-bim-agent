"""Audit written CONTAM 3.4 dimensions, forcing and steady mass flows."""

import csv
import math


def _section(lines, label):
    (start,) = [i for i, line in enumerate(lines) if line.endswith("! " + label + ":")]
    n = int(lines[start].split()[0])
    return [line.split() for line in lines[start + 2 : start + 2 + n]]


def _table(path, heading):
    with path.open(encoding="ascii", newline="") as stream:
        rows = list(csv.reader(stream, delimiter="\t"))
    if rows[0][2:] != heading or any(row[:2] != ["1/1", "00:00:00"] for row in rows[1:]):
        raise ValueError("Expected steady CONTAM output")
    return rows[1:]


def _dimensions(lines, spec, index):
    (start,) = [i for i, line in enumerate(lines) if line.split()[:3] == [str(index), "27", "dor_pl2"]]
    coefficients = list(map(float, lines[start + 2].split()))
    h, w, cd = coefficients[4:7]
    scale = math.sqrt(spec["open_area_fraction"])
    if (
        not 0 < cd <= 1
        or abs(h - spec["height_m"] * scale) > 1e-6
        or abs(w - spec["width_m"] * scale) > 1e-6
        or (scale > 0 and min(w, h, coefficients[0], coefficients[1]) <= 0)
    ):
        raise ValueError(
            "Written airflow element differs from requested free area or has rounded coefficients"
        )
    return dict(height_m=h, width_m=w, area_m2=h * w, cd=cd, linear_scale=scale)


def audit(folder, geometry, scenario, paths, results, density):
    lines = (folder / "model.prj").read_text(encoding="ascii").splitlines()
    if not lines[0].startswith("ContamW 3.4.") or "Simulation completed successfully." not in (
        folder / "model.xlog"
    ).read_text(encoding="ascii"):
        raise ValueError("Missing CONTAM completion record")
    (zone,) = _section(lines, "zones")
    if abs(float(zone[7]) - geometry["volume_m3"]) > 0.005001:
        raise ValueError("Written zone volume differs from source")
    spec = {w["uid"]: w for w in scenario["windows"]}
    if geometry.get("glazing_source") == "model":
        for uid, pane in geometry["openings"].items():
            a, b, c, _ = pane["polygon_m"]
            spec[uid] = dict(spec[uid], width_m=math.dist(a, b), height_m=math.dist(b, c))
    forcing = {uid: v["pressure_pa"] for uid, v in spec.items()}
    forcing["Space-1_leakage"] = scenario["airflow"]["leakage_pressure_pa"]
    names = {p.prjIndex: p.userName for p in paths}
    by_uid = {p["uid"]: p for p in results}
    links = _section(lines, "flow paths")
    rows = _table(folder / "model.lfr", ["Link", "dP (Pa)", "F0 (kg/s)", "F1 (kg/s)"])
    if (
        set(names.values()) != forcing.keys()
        or by_uid.keys() != forcing.keys()
        or len(forcing) != len(paths)
        or len(rows) != len(paths)
        or len(links) != len(paths)
        or len(results) != len(paths)
    ):
        raise ValueError("Unexpected CONTAM path inventory")
    ambient, indoor = _table(
        folder / "model.nfr", ["Node", "T (C)", "P (Pa)", "D (kg/m3)", "WS (m/s)", "WD (deg)"]
    )
    temp = scenario["airflow"]["isothermal_c"]
    if (
        int(ambient[2]) != 0
        or int(indoor[2]) != 1
        or float(ambient[6]) != 0
        or max(abs(float(r[3]) - temp) for r in (indoor, ambient)) > 0.001
    ):
        raise ValueError("Isothermal conditions differ in CONTAM")
    report = {}
    for index, (link, row) in enumerate(zip(links, rows), 1):
        name = names[index]
        p = by_uid[name]
        if (
            int(link[0]) != index
            or int(row[2]) != index
            or link[2:4] != ["-1", "1"]
            or float(link[14]) != 1
            or not math.isclose(float(link[15]), forcing[name], abs_tol=1e-8)
            or (p["from"], p["to"]) != ("ambient", "Space-1")
        ):
            raise ValueError("Unexpected CONTAM forcing, multiplier or path direction")
        dp, f0, f1 = map(float, row[3:6])
        if not all(map(math.isfinite, (dp, f0, f1))):
            raise ValueError("Nonfinite CONTAM flow")
        supply = sum(max(v, 0) for v in (f0, f1))
        exhaust = sum(max(-v, 0) for v in (f0, f1))
        for value, key in ((supply, "forward_m3_h"), (exhaust, "reverse_m3_h")):
            if not math.isclose(value * 3600 / density, p[key], abs_tol=1e-8):
                raise ValueError("Flow output differs from recorded mass flow")
        report[name] = dict(
            index=index,
            applied_pa=forcing[name],
            differential_pa=dp,
            opening=_dimensions(lines, spec[name], int(link[4])) if name in spec else None,
            inflow_kg_s=supply,
            outflow_kg_s=exhaust,
            inflow_m3_h=p["forward_m3_h"],
            outflow_m3_h=p["reverse_m3_h"],
        )
    supply = sum(p["inflow_kg_s"] for p in report.values())
    exhaust = sum(p["outflow_kg_s"] for p in report.values())
    if abs(supply - exhaust) > max(1e-7, 0.001 * max(supply, exhaust)):
        raise ValueError("Isothermal airflow fails the zone mass balance check")
    return dict(
        paths=report,
        reference_density_kg_m3=density,
        zone_pressure_pa=float(indoor[4]),
        mass_imbalance_kg_s=supply - exhaust,
        inflow_m3_h=supply * 3600 / density,
        outflow_m3_h=exhaust * 3600 / density,
    )
