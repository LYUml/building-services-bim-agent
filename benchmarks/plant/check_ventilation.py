"""Read-only second calculation for a reconciled four-port ventilation register.

Uses saved Revit evidence and original inputs. Does not import BSA calculations.
Run after native reopen and check the plotted sheets separately.
"""

from collections import defaultdict
from hashlib import sha256
import json
from math import dist, log10, pi
from pathlib import Path

import ezdxf
from pypdf import PdfReader


def check(condition, label):
    if not condition:
        raise ValueError(label)


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def route(item, by_uid, unit):
    """Walk from terminal to equipment using the unique upstream/downstream outlet."""
    (end,) = item["connectors"]
    parts = []
    seen = set()
    owner = item
    while owner["role"] != "MechanicalEquipment":
        check(owner["id"] not in seen, "Cycle")
        seen.add(owner["id"])
        (local,) = [
            p for p in owner["connectors"] if p["direction"] == end["direction"]
        ]
        (ref,) = local["references"]
        other = by_uid[ref["owner_unique_id"]]
        (remote,) = [p for p in other["connectors"] if p["id"] == ref["connector_id"]]
        (back,) = remote["references"]
        check(
            ref["api_connected_to"]
            and back["api_connected_to"]
            and back["owner_unique_id"] == owner["unique_id"]
            and back["connector_id"] == local["id"]
            and dist(local["origin_m"], remote["origin_m"]) <= 0.001
            and local["system_id"] == remote["system_id"] == end["system_id"]
            and {local["direction"], remote["direction"]} == {"In", "Out"}
            and abs(local["flow_m3h"] - remote["flow_m3h"]) <= 0.1,
            "Joint " + owner["mark"],
        )
        parts.append((other, remote))
        owner = other
    check(owner["mark"] == unit, "Wrong equipment")
    return end["flow_m3h"], parts[:-1]


def darcy(re, rel):
    if re < 2000:
        return 64 / re
    # Solve for inverse sqrt(f) by fixed point iteration instead of the library solver.
    x = 5.0
    for _ in range(32):
        x = -2 * log10(rel / 3.7 + 2.51 * x / max(4000, re))
    return 1 / x**2 if re >= 4000 else max(64 / re, 1 / x**2)


def resistance(parts, cfg, outdoor):
    total = 0.0
    branched = False
    for i, (e, p) in enumerate(parts):
        diameter = p["diameter_mm"] * 0.001
        speed = p["flow_m3h"] / 3600 / (pi * diameter**2 / 4)
        dynamic = cfg["rho"] * speed**2 / 2
        if e["role"] == "DuctCurves":
            re = speed * diameter / cfg["kinematic_viscosity"]
            factor = darcy(re, cfg["roughness_mm"] * 0.001 / diameter)
            a, b = e["axis_m"]
            total += factor * dist(a, b) / diameter * dynamic
        else:
            kind = cfg["families"][e["family"]]
            if kind == "tee":
                kind = "main" if branched else "terminal"
                branched = True
            total += cfg["k"][kind] * dynamic
        if i == len(parts) - 1:
            total += cfg["k"]["weather" if outdoor else "feed"] * dynamic
    if not (outdoor or branched):
        p = parts[0][1]
        speed = p["flow_m3h"] / 3600 / (pi * (p["diameter_mm"] / 2000) ** 2)
        total += cfg["k"]["terminal"] * 0.5 * cfg["rho"] * speed**2
    return total


def pressure(curve, q):
    for a, b in zip(curve, curve[1:]):
        if a[0] <= q <= b[0]:
            return (a[1] * (b[0] - q) + b[1] * (q - a[0])) / (b[0] - a[0])
    raise ValueError("Extrapolated fan curve")


def register(root, records):
    check(isinstance(records, list) and records, "Missing native registers")
    lines = defaultdict(list)
    for d in records:
        folder = root / d["sheet"]
        check(digest(folder / "Drawing.dwg") == d["dwg_sha256"], "Changed DWG")
        check(digest(folder / "Drawing.pdf") == d["plot_sha256"], "Changed plot")
        export = folder / "reopened/source-export.dxf"
        check(
            digest(export)
            == read(folder / "drawing-result.json")["native_export_sha256"],
            "Changed native export",
        )
        for text in ezdxf.readfile(export).modelspace().query("TEXT"):
            if text.dxf.layer == "H-NOTE":
                x, y, _ = text.dxf.insert
                band = "fan" if 406 <= y <= 480 else None
                if 106 <= y < 352:
                    band = "supply" if x < 418 else "extract"
                if band:
                    lines[d["sheet"], round(y, 2), band].append((x, text.dxf.text))
    tables = defaultdict(list)
    for (_, _, band), row in lines.items():
        tables[band].append([v for _, v in sorted(row)])
    return tables


def duties(targets):
    pending = set()
    values = {}

    def resolve(tag):
        check(tag in targets and tag not in pending, "Invalid duty link " + tag)
        if tag not in values:
            row = targets[tag]
            pending.add(tag)
            check(("flow_lps" in row) != ("sum_of" in row), "Duty basis " + tag)
            if "flow_lps" in row:
                values[tag] = row["flow_lps"]
            else:
                keys = row["sum_of"]
                check(
                    keys and len(set(keys)) == len(keys), "Duplicate duty link " + tag
                )
                values[tag] = sum(resolve(k) for k in keys)
            pending.remove(tag)
        return values[tag]

    return {k: resolve(k) for k in targets}


def verify(root):
    record = read(root / "reconcile.json")
    model = digest(root / "Air.rvt")
    check(
        model == record["model_sha256"] == digest(root / "after/submitted.rvt"),
        "RVT digest",
    )
    for name, key in [
        ("Duties.json", "duties"),
        ("Performance.pdf", "report"),
        ("pressure.json", "pressure"),
    ]:
        check(digest(root / name) == record[key + "_sha256"], "Changed " + name)
    data = read(root / "pressure.json")
    check(
        data["model_sha256"] == model
        and data["design_sha256"] == record["duties_sha256"],
        "Pressure inputs",
    )
    check(
        digest(root / "before/services.json") == record["before"]["capture_sha256"],
        "Prior capture",
    )
    check(
        digest(root / "after/services.json")
        == data["capture_sha256"]
        == record["after"]["capture_sha256"],
        "Capture",
    )
    design = read(root / "Duties.json")
    cfg = design["pressure"]
    elements = read(root / "after/services.json")["elements"]
    by_uid = {e["unique_id"]: e for e in elements}
    terminals = {e["mark"]: e for e in elements if e["role"] == "DuctTerminal"}
    targets = {t["mark"]: t for t in design["terminals"]}

    check(
        len(targets) == len(design["terminals"]) == len(terminals)
        and targets.keys() == terminals.keys(),
        "Terminal scope",
    )
    flows = duties(targets)
    old = {
        e["mark"]: e["connectors"][0]["flow_m3h"]
        for e in read(root / "before/services.json")["elements"]
        if e["role"] == "DuctTerminal"
    }
    prior = "equipment" in data["before"]

    pages = [
        " ".join(p.extract_text().split())
        for p in PdfReader(root / "Performance.pdf").pages
    ]
    records = record["register"]
    if "condensate" in design:
        pages = [p for p in pages if "MECHANICAL / DRAINAGE" not in p]
        records = [r for r in records if r["sheet"].startswith("M-6")]
    cells = register(root, records)
    output = []
    check(len(pages) == len(cfg["equipment"]), "Report page count")
    for mark, selected in sorted(cfg["equipment"].items()):
        (page,) = [s for s in pages if mark + " Ventilation performance" in s]
        check(
            all(data[k + "_sha256"] in page for k in ("model", "design", "capture")),
            "Report inputs",
        )
        (curves,) = [c["fan_curves"] for c in cfg["units"] if c["id"] == selected]
        for idx, (label, service, external) in enumerate(
            [("Supply", "supply", "intake"), ("Extract", "extract", "discharge")]
        ):
            side = label[0]
            flow = 0.0
            losses = {}
            branch = {}
            louvre = None
            outside = weather = None
            for tag, t in targets.items():
                if t["equipment"] != mark or t["service"] not in (service, external):
                    continue
                q, parts = route(terminals[tag], by_uid, mark)
                check(abs(q - flows[tag] * 3.6) <= 0.1, "Duty " + tag)
                if t["service"] == external:
                    check(louvre is None, "Duplicate weather connection " + mark)
                    louvre = tag
                    weather = resistance(parts, cfg, True)
                    outside = q
                else:
                    flow += q
                    losses[tag] = resistance(parts, cfg, False)
                    branch[tag] = parts[0][1]
            check(
                losses and louvre is not None and abs(outside - flow) <= 0.1,
                "Unbalanced air streams",
            )
            q = flow / 3600
            critical = max(sorted(losses), key=losses.get)
            fan = data["after"]["equipment"][mark]["sides"][side]
            check(set(losses) == set(fan["paths"]), "Path scope " + mark)
            for k, v in losses.items():
                check(
                    abs(v - fan["paths"][k]["duct_pa"]) < 1e-5
                    and abs(losses[critical] - v - fan["paths"][k]["balance_pa"])
                    < 1e-5,
                    "Path " + k,
                )
                port = branch[k]
                bore = port["diameter_mm"]
                velocity = port["flow_m3h"] / 3600 / (pi * (bore / 2000) ** 2)
                expected = [
                    mark,
                    k,
                    "%.2f" % (old[k] / 3.6) if prior else "-",
                    "%.2f" % (port["flow_m3h"] / 3.6),
                    "%.1f" % bore,
                    "%.2f" % velocity,
                    "%.3f" % v,
                    "%.3f" % (losses[critical] - v),
                    "INDEX" if k == critical else "-",
                ]
                check(expected in cells[service], "AutoCAD branch " + k)
                cells[service].remove(expected)
            clean = (
                losses[critical] + weather + cfg["unit_pa"][idx] + cfg["terminal_pa"]
            )
            loaded = clean + cfg["fan_reserve_pa"]
            margin = pressure(curves[side], q) - loaded
            watts = q * loaded / cfg["fan_eff"]
            check(
                fan["critical"] == critical and abs(fan["loaded_pa"] - loaded) < 1e-5,
                "Critical path " + mark,
            )
            check(abs(fan["fan_w"] - watts) < 1e-5 and margin >= 0, "Fan input " + mark)
            rows = [r for r in cells["fan"] if r[:2] == [mark, label]]
            check(rows, "Missing equipment " + mark)
            for row in rows:
                old_flow = (
                    "%.2f" % (sum(old[k] for k in losses) / 3.6) if prior else "-"
                )
                check(row[2:4] == [louvre, old_flow], "Prior flow or louvre " + mark)
                speed = float(row[9]) * 0.01
                check(0 < speed <= 1, "Speed outside curve " + mark)
                check(
                    abs(speed**2 * pressure(curves[side], q / speed) - loaded) < 0.1,
                    "Fan speed " + mark,
                )
                expected = [
                    critical,
                    "%.2f" % (q * 1000),
                    "%.2f" % clean,
                    "%.2f" % loaded,
                    "%.2f" % margin,
                    row[9],
                    "%.2f" % watts,
                ]
                check([row[5], row[4], *row[6:]] == expected, "AutoCAD values " + mark)
                check(" ".join([label, *expected]) in page, "Pressure report " + mark)
                cells["fan"].remove(row)
            output.append(
                dict(
                    unit=mark,
                    side=label,
                    critical=critical,
                    terminals=len(losses),
                    loaded_pa=loaded,
                    fan_w=watts,
                    margin_pa=margin,
                )
            )
    check(not any(cells.values()), "Unexpected register rows")
    return output


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(verify(parser.parse_args().folder), indent=2))
