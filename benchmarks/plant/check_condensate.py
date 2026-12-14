"""Independent read-only sizing check for a BSA air issue with sanitary drainage."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path

import ezdxf
from fluids.open_flow import V_Manning
from pypdf import PdfReader


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def drawings(folder, record):
    cells = defaultdict(list)
    for entry in record["register"]:
        name = entry["sheet"]
        if not name.startswith("M-7"):
            continue
        root = folder / name
        export = root / "reopened" / "source-export.dxf"
        check(digest(root / "Drawing.dwg") == entry["dwg_sha256"], name + " DWG")
        check(digest(root / "Drawing.pdf") == entry["plot_sha256"], name + " plot")
        check(
            digest(export)
            == read(root / "drawing-result.json")["native_export_sha256"],
            name + " readback",
        )
        for item in ezdxf.readfile(export).modelspace().query("TEXT"):
            x, y, _ = item.dxf.insert
            if item.dxf.layer == "H-NOTE" and 142 <= y <= 481:
                cells[name, round(y, 2)].append((x, item.dxf.text))
    return Counter(tuple(s for _, s in sorted(row)) for row in cells.values())


def follow(items, start, receiver, row):
    """Trace from equipment to receiver and independently check each pair and chord."""
    (outlet,) = [p for p in start["connectors"] if p["classification"] == "Sanitary"]
    check(
        outlet["flow_configuration"] == "Preset"
        and outlet["assigned_direction"] == "Out",
        "Driver",
    )
    rate = outlet["assigned_flow_m3h"] * 1000
    check(rate > 0, "Zero application")
    current = start
    out = outlet
    seen = set()
    slopes = []
    pipes = 0
    while True:
        check(current["id"] not in seen, "Repeated drain segment")
        seen.add(current["id"])
        (ref,) = out["references"]
        target = items[ref["owner_unique_id"]]
        (end,) = [p for p in target["connectors"] if p["id"] == ref["connector_id"]]
        (back,) = end["references"]
        check(
            out["direction"] == "Out"
            and end["direction"] == "In"
            and back["owner_unique_id"] == current["unique_id"]
            and back["connector_id"] == out["id"]
            and ref["api_connected_to"]
            and back["api_connected_to"]
            and math.dist(out["origin_m"], end["origin_m"]) < 1e-6,
            "Physical joint",
        )
        for p in [end, out]:
            check(
                p["classification"] == "Sanitary"
                and p["system_id"] == outlet["system_id"]
                and abs(p["diameter_mm"] - row["nominal_mm"]) < 0.01
                and abs(p["flow_m3h"] * 1000 - rate) < 0.0005,
                "Drain port",
            )
        if target is receiver:
            check(
                bool(
                    pipes
                    and slopes
                    and end["flow_configuration"] == "Calculated"
                    and end["assigned_direction"] == "In"
                ),
                "Receiver",
            )
            return dict(
                system=outlet["system_id"],
                flow=rate,
                pipes=pipes,
                ports=2 * len(seen),
                grade=min(slopes),
                drop=outlet["origin_m"][2] - end["origin_m"][2],
            )
        (out,) = [p for p in target["connectors"] if p is not end]
        a, b = end["origin_m"], out["origin_m"]
        if target["role"] == "PipeCurves":
            check(
                abs(target["flow_m3h"] * 1000 - rate) < 0.0005
                and all(
                    any(math.dist(p, k) < 1e-6 for k in target["axis_m"])
                    for p in [a, b]
                ),
                "Pipe",
            )
            pipes += 1
        else:
            check(target["role"] == "PipeFitting", "Passage")
        run = math.dist(a[:2], b[:2])
        check(a[2] > b[2], "Reversed fall")
        if run > 1e-8:
            slopes.append((a[2] - b[2]) / run)
        current = target


def verify(folder):
    record = read(folder / "reconcile.json")
    check(record["status"] == "reconciled", "Held issue")
    for path, key in [
        ("Air.rvt", "model"),
        ("Duties.json", "duties"),
        ("Performance.pdf", "report"),
        ("drainage.json", "drainage"),
    ]:
        check(digest(folder / path) == record[key + "_sha256"], "Changed " + path)
    capture = folder / "after/services.json"
    proof = read(folder / "drainage.json")
    check(
        digest(capture) == record["after"]["capture_sha256"] == proof["capture_sha256"]
        and digest(folder / "after/submitted.rvt")
        == record["model_sha256"]
        == proof["model_sha256"]
        and record["duties_sha256"] == proof["design_sha256"],
        "Drainage hashes",
    )
    a = read(capture)
    pages = [
        " ".join(p.extract_text().split())
        for p in PdfReader(folder / "Performance.pdf").pages
    ]
    pages = [p for p in pages if "MECHANICAL / DRAINAGE" in p]
    check(
        pages
        and all(
            proof[k + "_sha256"] in p
            for p in pages
            for k in ("model", "design", "capture")
        ),
        "Report references",
    )
    cells = drawings(folder, record)
    (table,) = a["drain_tables"]
    check(table["unit"] == "L/h" and not table.get("unavailable"), "Schedule units")
    rows = read(folder / "Duties.json")["condensate"]["branches"]
    check(
        Counter(s["source"] for s in rows) == Counter(r["mark"] for r in table["rows"]),
        "Schedule inventory",
    )
    items = {e["unique_id"]: e for e in a["elements"]}

    def named(tag):
        (e,) = [e for e in items.values() if e["mark"] == tag]
        return e

    evidence = []
    for r in rows:
        tag = r["source"]
        path = follow(items, named(tag), named(r["receiver"]), r)
        (system,) = [s for s in a["pipe_systems"] if s["id"] == path["system"]]
        (entry,) = [t for t in table["rows"] if t["mark"] == tag]
        (audit,) = [b for b in proof["branches"] if b["source"] == tag]
        load = r["load"]
        estimate = load.get("estimated_lph")
        if "intake" in load:
            (intake,) = named(load["intake"])["connectors"]
            (connected,) = [
                p
                for p in named(tag)["connectors"]
                if p["system_id"] == intake["system_id"]
            ]
            check(
                connected["direction"] == "In"
                and intake["classification"] == "OtherAir",
                "Intake",
            )
            estimate = (
                intake["flow_m3h"]
                * load["dry_air_kg_m3"]
                * load["removal_kg_kg"]
                * load["factor"]
                / load["liquid_kg_l"]
            )
        if estimate is None:
            check(load.get("pending") and audit["estimate_lph"] is None, "Missing duty")
        else:
            check(abs(estimate - audit["estimate_lph"]) < 0.0005, "Load " + tag)
        expected = max(r["test_lph"], estimate or 0)
        diameter = r["bore_mm"] / 1000
        area = math.pi * (diameter / 2) ** 2 / 2
        wetted = math.pi * diameter / 2
        cap = (
            V_Manning(area / wetted, r["minimum_grade"], r["manning_n"])
            * area
            * 3600000
        )
        check(
            cap >= expected
            and path["grade"] >= r["minimum_grade"] - 1e-8
            and abs(cap - audit["capacity_lph"]) < 1e-6
            and abs(path["flow"] - expected) < 0.0005
            and abs(float(entry["flow"].replace(",", ".")) - expected) < 0.000501,
            "Duty " + tag,
        )
        known = "m3h" in system
        check(
            not known or abs(system["m3h"] * 1000 - expected) < 0.0005, "System " + tag
        )
        display = (
            tag,
            r["receiver"],
            "%.1f" % r["nominal_mm"],
            "%.1f" % r["bore_mm"],
            "%.2f" % (path["grade"] * 100),
            "%.2f" % (r["minimum_grade"] * 100),
            "%.1f" % (path["drop"] * 1000),
            "%.4f" % r["manning_n"],
            "TBC" if estimate is None else "%.3f" % estimate,
            "%.3f" % r["test_lph"],
            "%.3f" % expected,
            "%.2f" % cap,
            "OK" if known else "TBC",
        )
        check(cells[display] == 1, "AutoCAD " + tag)
        del cells[display]
        text = " ".join(display[i] for i in (0, 1, 3, 4, 8, 9, 10, 11, 12))
        check(sum(text in p for p in pages) == 1, "Report " + tag)
        evidence.append(
            dict(
                source=tag,
                estimate_lph=estimate,
                capacity_lph=cap,
                system_available=known,
                **path,
            )
        )
    check(not cells, "Additional AutoCAD rows")
    return dict(warnings=len(a["warnings"]), branches=evidence)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(verify(parser.parse_args().folder), indent=2))
