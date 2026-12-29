"""Accept drawing links only for reconciled, local dwelling candidates."""

import csv
import json
from math import isclose
import re
from stat import FILE_ATTRIBUTE_REPARSE_POINT

from bsa.roomair.products.samsung_data import INDOOR as LOW_STATIC_INDOOR
from bsa.source_refs import file_hash


def requested_books(studies, pairs):
    """Resolve only study names here. Check each ID against the verified ledger later."""
    result = {}
    for label, directory in pairs:
        case, separator, uid = label.partition("@")
        if case not in studies or (separator and not re.fullmatch(r"C[0-9]{5}", uid)):
            raise ValueError("Expected a listed dwelling study or a study@C00001 candidate")
        requests = result.setdefault(case, {})
        if (uid or None) in requests:
            raise ValueError("Specify each dwelling candidate once")
        requests[uid or None] = directory
    return result


def candidates(saved, requests):
    """Allow non-default selections only when they passed this study's original checks."""
    result = {}
    index = {r["id"]: r for r in saved["candidates"]}
    for key, directory in requests.items():
        uid = key or saved["selected_id"]
        if saved["evaluator"] != "roomair" or uid not in index or not index[uid]["feasible"]:
            raise ValueError("Expected an evaluated dwelling candidate passing the original performance checks")
        if uid in result:
            raise ValueError("A dwelling candidate may have only one delivery")
        result[uid] = directory
    return result


def deliveries(study, saved, requests, check):
    """Keep default links separate so the viewer cannot fall back to the wrong assignment."""
    result = {}
    for uid, directory in candidates(saved, requests).items():
        row = next(r for r in saved["candidates"] if r["id"] == uid)
        package = _dwelling(study, saved, row, directory, check)
        if uid == saved["selected_id"]:
            result["dwelling"] = package
        else:
            result.setdefault("candidate_books", {})[uid] = package
    return result


def _read(path):
    return json.loads(path.read_bytes())


def _inventory(root):
    actual = {}
    for path in root.rglob("*"):
        if path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("Linked model or drawing")
        if path.is_file() and path != root / "evidence.json":
            actual[path.relative_to(root).as_posix()] = file_hash(path)
    if actual != _read(root / "evidence.json")["files"]:
        raise ValueError("Changed dwelling drawing inventory")
    return actual


def _zones(root, candidate):
    zones = {z["zone"]: z for z in _read(root / "performance.json")["zones"]}
    with (candidate / "zones.csv").open(encoding="utf8", newline="") as stream:
        schedule = list(csv.DictReader(stream))
    if len(zones) != len(schedule) or set(zones) != {z["zone"] for z in schedule}:
        raise ValueError("Missing thermal zones")
    for record in schedule:
        measured = zones[record["zone"]]
        if set(measured) != set(record) or any(str(v) != record[k] for k, v in measured.items()):
            raise ValueError("Changed zone schedule or thermostat")
    return zones


def _circuit(path, floor, zones):
    report = _read(path)
    if (report["failures"] or report["floor"] != floor["floor"]
            or any(report[k] != floor[k] for k in ("members", "ports", "joints"))
            or sorted(c["zone"] for c in report["circuits"]) != sorted(floor["rooms"])):
        raise ValueError("Different room circuits or failed geometry checks")
    for circuit in report["circuits"]:
        zone = zones[circuit["zone"]]
        if (circuit["room"] != zone["room_id"] or circuit["indoor"] != zone["indoor"]
                or circuit["failures"] or zone["floor"] != floor["floor"]
                or not isclose(circuit["pressure"]["spare_pa"], zone["spare_pa"], abs_tol=.001)
                or any(not isclose(circuit[k]["flow_l_s"], zone["supply_l_s"], abs_tol=1e-6)
                       for k in ("supply", "return_air"))):
            raise ValueError("Delivered circuit differs from the selected option")


def _mounting(report, summary, check, targets):
    from bsa.roomair.projection.joints import LIMIT_M

    # Native model coordinates can have different floating-point resolutions.
    # Match the projection tolerance, but never tolerate a different pass/fail decision.
    def same_mm(a, b):
        return isclose(a, b, rel_tol=0, abs_tol=1000 * LIMIT_M)

    if (report["schema"] != "bsa.dwelling-installation/1" or summary != report["summary"]
            or summary["file"] != "installation.json" or summary["field_verified"]
            or summary["construction_approved"] or summary["decision_disagreements"]):
        raise ValueError("Inconsistent installation record")
    if not check:
        raise ValueError("The original survey is required to link installation results")
    expected = check["circuits"]
    observed = [k for level in report["floors"] for k in level["units"]]
    failures = sorted(k for k, unit in expected.items() if unit["status"] == "fail")
    if (sorted(observed) != sorted(expected) or failures != summary["height_failures"]
            or failures and summary["status"] != "hold"):
        raise ValueError("Indoor mounting decision or room list differs")
    for level in report["floors"]:
        for zone, row in level["units"].items():
            bound = expected[zone]
            mounting = row["mounting"]
            keys = ("unit", "source_room", "status")
            dims = ("axis_mm", "upper_bound_mm", "margin_mm")
            if (mounting["indoor"] not in bound["products"] or any(mounting[k] != bound[k] for k in keys)
                    or any(not same_mm(mounting[k], bound[k]) for k in dims)):
                raise ValueError("Inconsistent indoor mounting geometry")
            for kind in targets:
                target = level["by_target"][kind][zone]
                if (not same_mm(target["margin_mm"], bound["margin_mm"])
                        or (target["margin_mm"] < 0) != (zone in failures)
                        or zone in failures and target["status"] != "hold"):
                    raise ValueError("Indoor height differs in native model")


def _book(root, files, summary, zones, installation):
    index = _read(root / "book/index.json")
    pages = index["pages"]
    if (index["schema"] != "bsa.dwelling-book/1" or index["summary"] != summary
            or summary["file"] != "drawings.pdf" or summary["rooms_csv"] != "book/rooms.csv"
            or summary["construction_approved"] or summary["sections"] != len(zones)
            or summary["pages"] != len(pages) or summary["links"] != len(index["references"])
            or not {"drawings.pdf", "book/rooms.csv"}.issubset(index["files"])
            or any(files.get(k) != v for k, v in index["files"].items())):
        raise ValueError("Incomplete or different dwelling book")
    for i, page in enumerate(pages, 1):
        if page["position"] != i or files.get(page["pdf"]) != page["sha256"]:
            raise ValueError("Reordered or changed dwelling sheets")
    with (root / "book/rooms.csv").open(encoding="utf-8-sig", newline="") as stream:
        entries = list(csv.DictReader(stream))
    if sorted(t["zone"] for t in entries) != sorted(zones):
        raise ValueError("Incorrect room list in dwelling book")
    if any(z.get("indoor") == LOW_STATIC_INDOOR for z in zones.values()) and summary.get("access_plans") != len(zones):
        raise ValueError("The low-static equipment requires a room access sheet for every zone")
    if summary.get("access_plans"):
        positions = {int(t["access_pdf_page"]) for t in entries}
        if summary["access_plans"] != len(zones) or len(positions) != len(zones):
            raise ValueError("Incomplete room access sheets")
        for t in entries:
            n = int(t["access_pdf_page"])
            if not 1 <= n <= len(pages) or pages[n - 1]["number"] != t["access_drawing"]:
                raise ValueError("Access panel reference disagrees with the dwelling book")
    for t in entries:
        zone = t["zone"]
        held = zone in installation["held_zones"]
        number = int(t["section_pdf_page"])
        if (any(str(v) != t.get(k) for k, v in zones[zone].items())
                or t["held_any_target"] != str(held) or not 1 <= number <= len(pages)
                or pages[number - 1]["number"] != t["section_drawing"]):
            raise ValueError("Dwelling book disagrees with annual performance, installation or sheet index")
    return dict(pages=len(pages), digest=files["drawings.pdf"], rooms_sha256=files["book/rooms.csv"])


def _dwelling(study, saved, row, name, check):
    if saved["evaluator"] != "roomair" or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError("Select a sibling dwelling evidence directory")
    root = study.parent / name
    if root.resolve() != root or not root.is_dir():
        raise ValueError("Use a physical sibling directory in the selected project")
    files = _inventory(root)
    delivery = _read(root / "delivery.json")
    candidate = study / row["id"]
    inputs = saved["inputs"]
    hashes = dict(model=inputs["model"], epw=inputs["epw"], energyplus=inputs["energyplus"],
                  config=inputs["annual"], evidence=file_hash(candidate / "evidence.json"))
    if (delivery["inputs_sha256"] != hashes or delivery["candidate"] != row["choices"]
            or delivery["metrics"] != row["metrics"] or delivery["failures"] or delivery["drawing_review"]
            or delivery["design_accepted"] or delivery["construction_issue"]):
        raise ValueError("Dwelling source, decision or coordination checks differ")
    zones = _zones(root, candidate)
    targets = {"ifc": "ifc", "sketchup": "skp", "blender": "blend"}
    floors = []
    for i, floor in enumerate(delivery["floors"], 1):
        sub = f"floor-{i:02d}"
        if (floor["folder"] != sub or floor["drawing"]["missing"] or floor["drawing"]["review"]
                or floor["drawing"]["file"] != "drawings/drawings.pdf"
                or sub + "/drawings/drawings.pdf" not in files):
            raise ValueError("Incomplete drawing links")
        for kind, suffix in targets.items():
            transfer = floor["targets"][kind]
            model = f"models/{kind}/model.{suffix}"
            if (transfer["file"] != model or sub + "/" + model not in files or transfer["air"] != "pass"
                    or transfer["status"] != "preserved" or transfer["failures"]):
                raise ValueError("Missing native model or unresolved transfer")
            _circuit(root / sub / f"circuits-{kind}.json", floor, zones)
        floors.append(dict(label=floor["floor"], folder=sub, pages=floor["drawing"]["pages"]))
    if sorted(z for f in delivery["floors"] for z in f["rooms"]) != sorted(zones):
        raise ValueError("Dwelling floor coverage")
    result = dict(directory=name, floors=floors, delivery_sha256=files["delivery.json"])
    if delivery["schema"] == "bsa.dwelling-delivery/2":
        _mounting(_read(root / "installation.json"), delivery["installation"], check, targets)
        result.update(installation_sha256=files["installation.json"])
        if "book" in delivery:
            result["book"] = _book(root, files, delivery["book"], zones, delivery["installation"])
    elif (delivery["schema"] != "bsa.dwelling-delivery/1" or "installation.json" in files
          or any(z["indoor"] == LOW_STATIC_INDOOR for z in zones.values())):
        raise ValueError("Unknown dwelling delivery format")
    return result
