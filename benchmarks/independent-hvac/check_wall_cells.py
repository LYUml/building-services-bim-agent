"""Controlled IFC relationship loss. Compare to the original graph and independent loads."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import ifcopenshell
from pypdf import PdfReader
import shapely as sh

from check_shared_air import SOURCE, check_project, occupants, with_simulation
from check_program import read, require, sha
import ports

PROJECTS = {
    "FIN": "10057fcf4fbbb92c34a46ceecbaa3574",
    "ITA": "2b653f05e8fd5819cf803ece82329a5d",
    "POL": "a68daae380a352dbc9d31cb2501f3891",
}
HERE = Path(__file__).parent


def strip(root):
    original = root / "original.ifc"
    require(sha(original) == SOURCE, "original KIT model required")
    edited = root / "links-omitted.ifc"
    empty = root / "spaces-omitted.ifc"
    require(not edited.exists() and not empty.exists(), "use a new destination")
    m = ifcopenshell.open(str(original))
    for relation in m.by_type("IfcRelSpaceBoundary"):
        m.remove(relation)
    m.write(str(edited))
    for room in m.by_type("IfcSpace"):
        m.remove(room)
    m.write(str(empty))


def source(root, tag):
    p = root / (tag + ".ifc")
    s = read(root / "verified" / tag / "survey.json")
    require(
        sha(p) == s["ifc_sha256"] and not s["construction_approved"], "survey identity"
    )
    return p, s


def audit(root):
    original, truth = source(root, "original")
    require(sha(original) == SOURCE, "original model")
    original_model = ifcopenshell.open(str(original))
    modified, recovered = source(root, "links-omitted")
    bare, empty = source(root, "spaces-omitted")
    stripped = ifcopenshell.open(str(modified))
    require(
        not stripped.by_type("IfcRelSpaceBoundary")
        and not ifcopenshell.open(str(bare)).by_type("IfcSpace"),
        "negative controls",
    )
    require(
        len(truth["rooms"]) == len(recovered["rooms"]) == 82
        and truth["elements"] == recovered["elements"],
        "room solids",
    )
    expected = {r.GlobalId: r for r in original_model.by_type("IfcSpace")}
    require(set(expected) == set(recovered["rooms"]), "original IFC identities")
    counts = Counter()
    keys = set()
    windows = set()
    walls = set()
    unresolved = set()
    for guid, record in recovered["rooms"].items():
        if "boundary_source" not in record:
            require(
                record["storey"] == "Dachgeschoss" and not record["wall_boundaries"],
                "only roof remains",
            )
            unresolved.add(guid)
            continue
        declarations = expected[guid].BoundedBy
        wall_sides = {
            (r.RelatedBuildingElement.GlobalId, r.InternalOrExternalBoundary)
            for r in declarations
            if r.RelatedBuildingElement and r.RelatedBuildingElement.is_a("IfcWall")
        }
        glass = {
            r.RelatedBuildingElement.GlobalId
            for r in declarations
            if r.RelatedBuildingElement
            and r.RelatedBuildingElement.is_a("IfcWindow")
            and r.InternalOrExternalBoundary == "EXTERNAL"
        }
        refs = record["wall_boundaries"]
        require(
            record["boundary_source"] == "closed_wall_sections"
            and all(
                r["relationship"] is None and r["kind"] == "INFERRED" for r in refs
            ),
            "boundary evidence",
        )
        require(
            len(refs) == len(wall_sides)
            and {(r["wall"], r["boundary"]) for r in refs} == wall_sides,
            "wall and exposure",
        )
        require(
            record["exterior_windows"] == sorted(glass)
            and not windows.intersection(glass),
            "glazing",
        )
        windows.update(glass)
        walls.update(k for k, v in wall_sides)
        keys.add(guid)
        counts[record["storey"]] += 1
    require(len(keys) == 79 and len(unresolved) == 3 and len(windows) == 206, "scope")
    require(
        {
            k
            for v in recovered["wall_sections"].values()
            for k in v.get("unresolved", [])
        }
        == unresolved,
        "missing holds",
    )
    require(not empty["rooms"] and empty["pending"], "absence of rooms")
    polygons = {
        e["guid"]: sh.from_wkt(e["wkt"]) for e in truth["elements"] if e["guid"] in keys
    }
    remaining = set(keys)
    for floor, level in empty["wall_sections"].items():
        require(level["status"] == "review", "missing identity")
        for cell in level["candidates"]:
            p = sh.from_wkt(cell["wkt"])
            matches = {
                g
                for g in remaining
                if truth["rooms"][g]["floor"] == floor
                and p.equals(sh.set_precision(polygons[g], 1e-6))
            }
            require(len(matches) == 1 and "guid" not in cell, "enclosure discrepancy")
            remaining -= matches
    require(not remaining, "incomplete cell coverage")
    shells = {}
    for code, checksum in PROJECTS.items():
        path, survey = source(root, "BIM4EEB_DEMONSTRATION_BLDG_" + code)
        require(
            hashlib.md5(path.read_bytes(), usedforsecurity=False).hexdigest()
            == checksum,
            "source copy",
        )
        require(
            not survey["rooms"]
            and survey["pending"]
            and all(v["status"] == "review" for v in survey["wall_sections"].values()),
            "private room layouts",
        )
        shells[code] = dict(
            sha256=sha(path),
            candidates=sum(
                len(v.get("candidates", [])) for v in survey["wall_sections"].values()
            ),
            issues=len(survey["pending"]),
            confirmed=0,
        )
    return dict(
        original=SOURCE,
        missing_links=sha(modified),
        missing_spaces=sha(bare),
        removed_relations=len(original_model.by_type("IfcRelSpaceBoundary")),
        verified_rooms=len(keys),
        storeys=dict(counts),
        unresolved=len(unresolved),
        area_m2=round(sum(p.area for p in polygons.values()), 4),
        wall_identities=len(walls),
        room_wall_pairs=sum(
            len(recovered["rooms"][k]["wall_boundaries"]) for k in keys
        ),
        windows=len(windows),
        shells=shells,
    )


def issued(root, folder, *, same_annual=True):
    brief = read(folder / "brief.json")
    task = with_simulation(read(HERE / "shared-air.json"))
    task["room_program"]["rooms"] = {
        "a180167": {"source": "Revised brief", "people": 9}
    }
    require(brief == task, "only the existing office 304 change")
    comparison = read(HERE / "shared-annual-result.json")["annual-change"]
    require(
        sha(folder / "brief.json") == comparison["sha256"]["Brief"], "brief identity"
    )
    zones = occupants(root / "original.ifc", brief)
    path = folder / "issued"
    result = check_project(folder, zones, brief, model_path=root / "links-omitted.ifc")
    require(result.keys() == comparison.keys(), "comparison scope")
    for k, v in comparison.items():
        if k not in ("report", "sha256") and (k != "annual" or same_annual):
            require(result[k] == v, "original design differs " + k)
    reader = ports.summary(
        ports.verify(
            folder / "independent",
            path / "Air.rvt",
            sorted(path.glob("M-*/Drawing.dwg")),
        )
    )
    reference = read(HERE / "reopened-ports.json")["shared_changed"]
    for k in (
        "status",
        "errors",
        "pending",
        "objects",
        "ports",
        "connections",
        "flow_m3h",
        "duct_m",
        "warnings",
        "terminal_paths",
        "linear_dimensions",
        "text_items",
    ):
        require(reader[k] == reference[k], "physical discrepancy " + k)
    require(
        reader["status"] == "pass"
        and set(reader["flow_m3h"].values()) == {result["supply_m3h"]},
        "readback",
    )
    require(
        reader["model_sha256"] == result["sha256"]["Revit"]
        and reader["dwg_sha256"]
        == [result["sha256"][k] for k in ("M-101", "M-501", "M-601")],
        "host issue set",
    )
    report = PdfReader(path / "Performance.pdf")
    text = " ".join(" ".join(p.extract_text() for p in report.pages).split())
    require(
        "Wall exposure and window assignment inferred from closed sections" in text,
        "report inference",
    )
    return dict(
        hashes=result["sha256"],
        report=result["report"],
        pages=len(report.pages),
        selected=result["annual"]["selected"],
        trials=len(result["annual"]["trials"]),
        annual=result["annual"]["readback"],
        people=result["people"],
        rooms=len(zones),
        outdoor_m3h=result["outdoor_m3h"],
        openings=result["openings"],
        minimum_reserve_pa=result["reserve_pa"],
        independent=reader,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--strip", action="store_true")
    mode.add_argument("--issue", type=Path)
    args = parser.parse_args()
    if args.strip:
        strip(args.root)
    else:
        result = audit(args.root)
        if args.issue:
            result["delivery"] = issued(args.root, args.issue)
        print(json.dumps(result, indent=2, allow_nan=False))
