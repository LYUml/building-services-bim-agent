"""Independent building-wide check. Imports no BSA solver, CAD or host code."""

from math import dist, log10, fsum
from pathlib import Path
from statistics import mean
import runpy
import shapely as sh

base = runpy.run_path(str(Path(__file__).resolve().parents[1] / "platform/judge.py"))


def review(m, b, p, hashes):
    cfg = b["split"]
    choices = {r["key"]: r for r in p.get("choices", [])}
    levels = list(dict.fromkeys(z["floor"] for z in m["zones"]))
    if (
        not cfg["all_storeys"]
        or len(choices) != len(p.get("choices", []))
        or set(choices) != {z["key"] for z in m["zones"]}
    ):
        return dict(checks=1, failures=["incomplete scope"], passed=False, quality=0)
    windows = m["receivers"]["combined" if len(levels) > 1 else levels[0]]
    checks = 0
    errors = []
    details = {}
    clearances = []
    for level in levels:
        zones = [z for z in m["zones"] if z["floor"] == level]
        data = dict(m, zones=zones, receivers={level: windows})
        plan = dict(p, choices=[choices[z["key"]] for z in zones])
        result = base["review"](data, b, plan, hashes)
        if "details" not in result:
            return result
        errors.extend(result["failures"])
        checks += result["checks"]
        details.update(result["details"])
        walls = sh.union_all(
            [
                sh.from_wkt(e["wkt"])
                for e in m["elements"]
                if e["floor"] == level and e["kind"] == "COLUMN"
            ]
        )
        for z in zones:
            k = z["key"]
            bay = m["mounts"][k][choices[k]["mount"]]
            u, v = bay["along"]
            d, _ = base["base"]["unit"](z, b)
            width, depth, height = (
                mm / 1000 for mm in b["products"]["devices"][d[0]]["size_mm"]
            )
            x, y = bay["anchor"]
            space = choices[k].get("setback_m", cfg["back_from_inner_face_m"])
            front = space + depth + cfg["discharge_m"]
            back = cfg["back_from_inner_face_m"] - 0.2
            centre_z = z["z"] + z["h"] - cfg["condenser_drop_m"]
            envelope = sh.LineString(
                [(x + t * v, y - t * u) for t in (back, front)]
            ).buffer(width / 2 + cfg["access_side_m"], cap_style="flat")
            for name, previous, h, area in clearances:
                if abs(centre_z - previous) <= (height + h) / 2 and area.intersects(
                    envelope
                ):
                    errors.append(k + " outdoor access overlaps " + name)
            clearances.append((k, centre_z, height, envelope))
            radius = max(0.51, d[7] / 2000 + 0.075)
            poly = sh.from_wkt(z["wkt"])
            t = cfg["setout_tolerance_m"]
            for step in (-t, 0, t):
                line = sh.LineString(
                    [
                        (a - v * step, c + u * step)
                        for a, c in (details[k]["supply"], details[k]["ret"])
                    ]
                )
                checks += 1
                if (
                    not poly.covers(line)
                    or line.distance(poly.boundary) < radius - 1e-9
                    or (not walls.is_empty and line.distance(walls) <= radius)
                ):
                    errors.append(k + " true circular allowance")
    # Verify the complete 3D inventory rather than summing floor maxima.
    levels_db = {}
    for w in windows:
        records = {}
        for name, choice in details.items():
            d = dist(w["xyz"], choice["outdoor"])
            pwr = b["products"]["devices"][choice["indoor"]]["cooling_lwa"]
            records["O" + name[1:]] = (
                pwr + 10 * log10(cfg["directivity"]) - 20 * log10(d) - 11
            )
        levels_db[w["id"]] = records
    if not levels_db or len(levels_db) != len(windows):
        raise ValueError("Missing or duplicate receiver")
    peak = max(
        10 * log10(fsum(10 ** (db / 10) for db in rec.values()))
        for rec in levels_db.values()
    )
    checks += 2  # complete separation inventory and simultaneous window peak
    if peak > cfg["window_dba"]:
        errors.append("Combined receiver limit")
    score = mean(q["score"] for q in details.values()) + max(
        0, min(20, cfg["window_dba"] - peak)
    )
    return dict(
        passed=not errors,
        failures=errors,
        checks=checks,
        quality=score,
        worst_dba=peak,
        details=details,
        windows=len(windows),
        window_levels=levels_db,
    )
