"""Post-submission, independent readback. Never writes native deliverables or modifies grades."""

import json
import hashlib
import sqlite3
import math
from pathlib import Path
from contextlib import closing
import shapely as sh
import ezdxf
from pypdf import PdfReader


def read(p):
    return json.loads(Path(p).read_bytes().decode("utf-8-sig"))


def sha(p):
    with Path(p).open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def require(condition, where):
    if not condition:
        raise ValueError("Readback discrepancy " + where)


def verify(folder, zones, *, split=None):
    record = read(folder / "issue.json")
    files = record["sha256"]
    for name, p in [
        ("Proposal", "plan.json"),
        ("Revit", "Air.rvt"),
        ("Readback", "reopened.json"),
        ("Annual", "energy/annual.json"),
    ]:
        require(files[name] == sha(folder / p), p)
    receipt = read(folder / "reopened.json")
    submitted = (
        {v["key"]: v for v in read(folder / "plan.json")["rooms"]}
        if split is None
        else split["submitted"]
    )
    meter = read(folder / "energy/annual.json")
    rooms = receipt["survey"]["areas"]
    objects = receipt["items"]
    require(
        record["revit_exit"] == 0
        and len(rooms) == len(zones)
        and len(objects) == len(zones) * 5 == receipt["editable"],
        "inventory",
    )
    require(len(set(v["uid"] for v in objects.values())) == len(objects), "identities")
    for z in zones:
        k = z["key"]
        j = k[1:]
        t = submitted[k]
        require(abs(rooms[k] / z["net_area_m2"] - 1) < 0.01, "area " + k)
        s = objects["S" + j]
        u = objects["U" + j]
        r = objects["R" + j]
        require(
            math.dist(t["coords"], s["xyz"][:2] + r["xyz"][:2]) < 0.0002
            and u["selection"] == t["indoor"] + " / " + t["outdoor"],
            "product or placement " + k,
        )
        q = t["q_lps"] * 3.6
        require(
            s["writable_flow"]
            and r["writable_flow"]
            and max(abs(x["airflow"] - q) for x in [s, r]) < 0.04,
            "terminal duty " + k,
        )
        for lhs, rhs in [("R", "BR"), ("BR", "U"), ("U", "BS"), ("BS", "S")]:

            def peer(first, other, direction):
                ports = [
                    p
                    for p in objects[first + j]["ports"]
                    if p["connected"]
                    and p["owners"] == [other + j]
                    and p["direction"] == direction
                    and abs(p["flow"] - q) < 0.04
                    and abs(p["mm"] - t["diameter_mm"]) < 0.011
                ]
                require(len(ports) == 1, "edge " + first + other + k)
                return ports[0]["xyz"]

            require(
                math.dist(peer(lhs, rhs, "Out"), peer(rhs, lhs, "In")) < 0.0002,
                "port position " + k,
            )
    targets = meter["base"].get("solar_targets", [])
    shgc = f"{meter['alternative']['shgc']:g}"
    require(
        receipt["survey"].get("solar_targets", {})
        == {
            k: f"Proposed solar control / SHGC {shgc} / verify on site" for k in targets
        },
        "room solar targets",
    )
    require(bool(targets) == ("initial" in meter), "missing original control")
    n = 0
    plots = []
    for idx, entry in enumerate(record["sheets"]):
        label = entry["sheet"]
        path = folder / label
        d = read(path / "drawing-result.json")
        require(
            sha(path / "Drawing.dwg") == files[label] == d["dwg_sha256"]
            and sha(path / "Drawing.pdf") == entry["plot"]["pdf_sha256"]
            and d["native_reopen_pass"]
            and entry["plot"]["pdf_reference_pass"],
            "drawing " + label,
        )
        export = path / "reopened/source-export.dxf"
        require(sha(export) == d["native_export_sha256"], "export " + label)
        ms = ezdxf.readfile(export).modelspace()
        if split:
            split["drawing"](label, ms)
            if label.startswith("M-5"):
                plots.append(sha(path / "Drawing.pdf"))
                continue
        text = [
            e.dxf.text for e in ms if e.dxftype() == "TEXT" and e.dxf.layer == "H-NOTE"
        ]
        require(any(label in v for v in text), "sheet identity")
        affected = [
            z["key"] for z in zones if z["index"] == idx and z["key"] in targets
        ]
        require(
            [v for v in text if "Proposed SHGC" in v]
            == (
                [
                    f"Proposed SHGC {shgc}   /   "
                    + ", ".join(affected)
                    + "   /   Verify glazing on site."
                ]
                if affected
                else []
            ),
            "drawing solar targets " + label,
        )
        walls = [
            e
            for e in ms
            if e.dxftype() == "LWPOLYLINE" and e.dxf.layer.startswith("A-")
        ]
        bound = sh.total_bounds([sh.Polygon(e.get_points("xy")) for e in walls])
        dimensions = sorted(
            e.get_measurement() for e in ms if e.dxftype() == "DIMENSION"
        )
        require(
            len(dimensions) == 2
            and math.dist(dimensions, sorted(bound[2:] - bound[:2])) < 0.05,
            "dimension " + label,
        )
        for z in zones:
            if z["index"] != idx:
                continue
            k = z["key"]
            j = k[1:]
            t = submitted[k]
            s = objects["S" + j]
            u = objects["U" + j]
            entries = [i for i, line in enumerate(text) if line == k]
            require(len(entries) == 3, "plan and schedules " + k)
            i, h, _ = entries
            require(
                text[i + 5 : i + 8]
                == [
                    u["selection"].split(" / ")[0],
                    f"{s['airflow'] / 3.6:g}",
                    f"{objects['BS' + j]['mm']:g}",
                ],
                "equipment table " + k,
            )
            require(
                text[h + 4 : h + 6] == [str(round(x * 1000)) for x in s["xyz"][:2]],
                "supply setout " + k,
            )
            require(
                text[h + 7]
                == f"{100 * meter['base']['zones'][k]['comfort']['fraction']:.1f}%",
                "comfort table " + k,
            )
            for mark, layer in [("U", "H-UNIT"), ("S", "H-SUPPLY"), ("R", "H-RETURN")]:
                point = sh.Point(*(1000 * x for x in objects[mark + j]["xyz"][:2]))
                require(
                    any(
                        sh.Polygon(e.get_points("xy")).centroid.distance(point) < 0.1
                        for e in ms
                        if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == layer
                    ),
                    "plan position " + mark + j,
                )
            n += 1
        plots.append(sha(path / "Drawing.pdf"))
    require(n == len(zones), "omitted level")
    power = {}
    variants = ["base", "alternative", "reference"] + (["initial"] if targets else [])
    if meter.get("cooling_basis", {}).get("rooms"):
        variants.append("near_rating")
    for name in variants:
        run = folder / "energy" / name
        require(
            sha(run / "eplusout.sql") == meter[name]["sql_sha256"]
            and sha(run / "model.idf") == meter[name]["idf_sha256"]
            and sha(run / "climate.epw") == meter["weather_sha256"],
            "simulation files",
        )
        with closing(
            sqlite3.connect(
                (run / "eplusout.sql").resolve().as_uri() + "?mode=ro", uri=True
            )
        ) as conn:
            if targets:
                glass = conn.execute(
                    "SELECT ZoneName, SurfaceName, Name FROM Surfaces JOIN Constructions USING(ConstructionIndex) JOIN Zones USING(ZoneIndex) WHERE ClassName='Window'"
                ).fetchall()
                changed = set(targets) if name in ("base", "near_rating") else set()
                require(
                    {z for z, _, c in glass if c == "SOLARTARGET"} == changed
                    and all(
                        c == ("SOLARTARGET" if zone in changed else "WINDOW")
                        and meter[name]["windows"].get(w) == c
                        for zone, w, c in glass
                    ),
                    "glazing construction " + name,
                )
            rows = conn.execute(
                "SELECT COUNT(*),COUNT(DISTINCT TimeIndex),SUM(Value) FROM ReportData JOIN ReportDataDictionary USING(ReportDataDictionaryIndex) WHERE Name='Electricity:Facility' AND ReportingFrequency='Hourly' AND Units='J'"
            ).fetchone()
        require(
            rows[:2] == (8760, 8760)
            and abs(rows[2] / 3600000 - meter[name]["total_kwh"]) < 0.001,
            "annual meter " + name,
        )
        power[name] = round(rows[2] / 3600000, 3)
    pdf = PdfReader(folder / "Performance.pdf")
    text = " ".join(p.extract_text() for p in pdf.pages)
    require(
        sha(folder / "Performance.pdf") == record["report_sha256"]
        and len(pdf.pages) == record["pages"]
        and all(
            word in text
            for word in [
                *submitted,
                *files.values(),
                *(f"{meter[k]['total_kwh']:.1f}" for k in power if k != "near_rating"),
            ]
        ),
        "report",
    )
    if "near_rating" in power:
        test = meter["near_rating"]
        delta = test["total_kwh"] - meter["base"]["total_kwh"]
        basis = meter["cooling_basis"]
        require(
            basis["status"] == "review"
            and not basis["verified_rating"]
            and basis["sensitivity_only"]
            and abs(delta - basis["annual_delta_kwh"]) < 1e-6
            and all(
                word in text
                for word in [
                    "Cooling capacity and fan heat",
                    test["sql_sha256"],
                    test["idf_sha256"],
                    f"{test['total_kwh']:.2f}",
                    f"{delta:+.2f} kWh",
                ]
            ),
            "cooling capacity comparison",
        )
    return dict(
        rooms=n,
        physical_edges=4 * n,
        editable=len(objects),
        plots=plots,
        pages=len(pdf.pages),
        kwh=power,
        model=files["Revit"],
        report=record["report_sha256"],
        warnings=record["host_warnings"],
        checks_failed=record["checks_failed"],
        review=record["comfort_review"],
        speed=record["speed_review"],
    )


if __name__ == "__main__":
    import sys

    root = Path(sys.argv[1]).resolve()
    result = []
    for record in read(root / "anonymous.json"):
        case = record["case"]
        slot = record["slot"]
        d = root / case
        native = read(d / (slot + "-native.json"))
        if not native["completed"]:
            result.append(dict(case=case, slot=slot, completed=False))
            continue
        package = d / (slot + "-issue")
        require(sha(package / "plan.json") == record["plan_sha256"], "submission")
        metrics = verify(package, read(d / "inputs/building.json")["zones"])
        result.append(dict(case=case, slot=slot, completed=True, **metrics))
    with (root / "independent.json").open("x") as fp:
        json.dump(result, fp, indent=2)
