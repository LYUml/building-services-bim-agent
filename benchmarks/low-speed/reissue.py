"""Audit regenerated issues against committed decisions. Never changes a study score."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
import math
from pathlib import Path
import runpy
import sqlite3

import ezdxf
from pypdf import PdfReader
import shapely as sh

HERE = Path(__file__).resolve().parent
native = runpy.run_path(str(HERE.parent / "split-system/verify.py"))
read, sha, require = (native[k] for k in ("read", "sha", "require"))
review = runpy.run_path(str(HERE / "judge.py"))["review"]
reconcile = runpy.run_path(str(HERE.parent / "exposure/verify_ratings.py"))["reconcile"]


def thermal(energy, rooms):
    report = read(energy / "annual.json")
    results = {}
    for case in ("base", "reference", "alternative", "near_rating"):
        row = report[case]
        d = energy / case
        db = d / "eplusout.sql"
        log = (d / "eplusout.err").read_text(errors="replace")
        require(
            sha(db) == row["sql_sha256"] and sha(d / "model.idf") == row["idf_sha256"],
            "simulation hash",
        )
        require(
            "not fully enclosed" not in log.lower() and row["hours"] == 8760,
            "annual enclosure",
        )
        warnings = [s.strip() for s in log.splitlines() if "Warning **" in s]
        require(warnings == row["warnings"], "warning list")
        with closing(
            sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
        ) as con:
            zones = {
                k: (a, v)
                for k, a, v in con.execute(
                    "SELECT ZoneName,FloorArea,Volume FROM Zones"
                )
            }
        require(
            zones.keys() == rooms.keys() == row["volumes_m3"].keys(), "thermal zones"
        )
        for k, (area, vol) in zones.items():
            z = rooms[k]
            require(
                math.isclose(area, z["sim_area_m2"], rel_tol=1e-6)
                and math.isclose(vol, z["sim_area_m2"] * z["h"], rel_tol=1e-6)
                and vol == row["volumes_m3"][k],
                "thermal dimensions " + k,
            )
        results[case] = dict(
            hvac_kwh=round(row["hvac_kwh"], 6),
            warnings=len(warnings),
            hours=row["hours"],
            zones=len(zones),
            idf=sha(d / "model.idf"),
            sql=sha(db),
        )
    return results


def survey(rooms, raw, frame):
    """Compare shared endpoints directly with the source WKT in either direction."""
    if not frame:
        require("frame" not in raw, "unreported rotation")
        return
    native_frame = raw["frame"]
    angle = math.radians(-frame["project_rotation_deg"])
    c, s = math.cos(angle), math.sin(angle)

    def mapped(p):
        x, y, z = p
        return (x * c - y * s, x * s + y * c, z)

    for p, q in zip(
        [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)],
        native_frame["basis_m"],
        strict=True,
    ):
        require(math.dist(mapped(p), q) < 1e-8, "basis")
    expected = []
    for z in rooms.values():
        points = [(x, y, z["z"]) for x, y in sh.from_wkt(z["wkt"]).exterior.coords]
        expected.extend(zip(points, points[1:]))
    lines = native_frame["edges"]
    require(
        len(lines) == len({e["uid"] for e in lines}) == len(expected) == frame["edges"],
        "separator count",
    )
    worst = 0
    for line in lines:
        a, b = line["shared_m"]
        for x, y in zip(line["internal_m"], [a, b], strict=True):
            require(math.dist(mapped(x), y) < 1e-7, "shared endpoint")
        error, i = min(
            (max(math.dist(a, p), math.dist(b, q)), i)
            for i, edge in enumerate(expected)
            for p, q in (edge, edge[::-1])
        )
        expected.pop(i)
        worst = max(worst, error)
    require(
        worst < 1e-5 and abs(worst - frame["max_error_m"]) < 1e-9,
        "separator coordinates",
    )


def drawings(folder, issue):
    notes = []
    for sheet in issue["sheets"]:
        number = sheet["sheet"]
        d = folder / number
        ms = ezdxf.readfile(d / "reopened/source-export.dxf").modelspace()
        outlines = []
        for entity in ms.query("LINE LWPOLYLINE"):
            if entity.dxf.layer not in {"A-WALL", "A-GLAZ", "A-DOOR"}:
                continue
            if entity.dxftype() == "LINE":
                points = [entity.dxf.start.xy, entity.dxf.end.xy]
            else:
                points = list(entity.get_points("xy"))
                if entity.closed:
                    points.append(points[0])
            outlines.append(sh.LineString(points))
        require(outlines, "missing architectural context")
        index = sh.STRtree(outlines)
        leaders = ms.query('LINE[layer=="H-NOTE"]')
        if number.startswith("M-0"):
            require(leaders, "missing tag leaders")
        for e in leaders:
            path = sh.LineString([e.dxf.start.xy, e.dxf.end.xy])
            require(
                not len(index.query(path, predicate="intersects")),
                "crossing leader " + number,
            )
        if number.startswith("M-0") and issue["project_frame"]:
            notes.extend(
                e.dxf.text
                for e in ms.query("TEXT")
                if e.dxf.text.startswith("Shared XY follows the survey.")
            )
    if issue["project_frame"]:
        line = "Shared XY follows the survey. Survey to Revit internal XY rotates 0.2 deg clockwise about the origin. Checked 12 room edges."
        require(
            notes == [line] * sum(t["sheet"].startswith("M-0") for t in issue["sheets"])
            and line in PdfReader(folder / "Performance.pdf").pages[0].extract_text(),
            "523 orientation note",
        )


def check(base, case, expected, choices, brief_hash):
    folder = base / "issued"
    issue = read(folder / "issue.json")
    inputs = [base / "building.json", base / "brief.json"]
    model, brief = map(read, inputs)
    plan = read(folder / "plan.json")
    hashes = list(map(sha, inputs))
    doc = issue["sha256"]
    require(
        hashes == [case["input"], brief_hash] == [doc["Model"], doc["Brief"]]
        and sha(folder / "plan.json") == doc["Proposal"],
        "inputs",
    )
    ordered = sorted(plan["choices"], key=lambda v: v["key"])
    key = sha256(
        json.dumps(
            ordered, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()
    require(key == choices, "changed decision")
    grade = review(model, brief, plan, hashes)
    require(
        grade["passed"]
        and grade["quality"] == expected["quality"]
        and grade["checks"] == expected["checks"],
        "changed grade",
    )
    data = native["verify"](folder, model, brief, grade)
    require(
        not data["warnings"]
        and not data["checks_failed"]
        and not data["review"]
        and issue["revit_exit"] == 0
        and not issue["construction_approved"],
        "native review",
    )
    rooms = {z["key"]: z for z in model["zones"]}
    survey(rooms, read(folder / "reopened.json")["survey"], issue["project_frame"])
    drawings(folder, issue)
    field = read(base / "field/field-review.json")
    require(
        field["measurements_sha256"]
        == doc["Traverse"]
        == sha(folder / "field-template.json")
        and field["status"] == "review"
        and not field["failed"]
        and field["pending"]
        and not field["construction_approved"],
        "field status",
    )
    return dict(
        case=case["case"],
        building=case["building"],
        choices_sha256=key,
        checks=grade["checks"],
        frame=issue["project_frame"],
        field_pending=len(field["pending"]),
        annual=thermal(folder / "energy", rooms),
        rating=reconcile(folder / "energy", rooms),
        **{
            k: data[k]
            for k in (
                "rooms",
                "model",
                "editable",
                "physical_edges",
                "pipe_edges",
                "dwgs",
                "plots",
                "report",
                "pages",
                "coordination",
                "warnings",
                "checks_failed",
            )
        },
    )


def audit(root):
    evidence = read(HERE / "evidence.json")
    run = read(HERE / "audit.json")
    freeze = evidence["frozen"]
    require(run["revision"] == freeze["revision"], "freeze")

    def arm(rows):
        return {r["case"]: r for r in rows if r["arm"] == "bsa"}

    expected, hashes = arm(evidence["submissions"]), arm(run["submissions"])
    issues = []
    for case in freeze["cases"]:
        k = case["case"]
        issues.append(
            check(
                root / k,
                case,
                expected[k],
                hashes[k]["choices_sha256"],
                freeze["brief"],
            )
        )
    return dict(comparison=freeze["revision"], release_credit=False, issues=issues)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = audit(args.root.resolve())
    with args.output.open("x", encoding="utf8", newline="\n") as f:
        json.dump(data, f, indent=2, allow_nan=False)
        f.write("\n")
