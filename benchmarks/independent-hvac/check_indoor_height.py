"""Read-only development check of FDXM headroom, including a named IFC air layer.

Supports vertical positive-sense stacks extruded down from their top. Refuse
other representations here. The production implementation has wider coverage.
"""

import json
import math
from pathlib import Path
import sys
from xml.etree import ElementTree
from zipfile import ZipFile

import ezdxf
import ifcopenshell
import ifcopenshell.geom
from ifcopenshell.util import element, placement, shape, unit
import numpy as np
from pypdf import PdfReader
import shapely as sh
from shapely.affinity import rotate

from check_program import require, read, sha

GUIDE = "76290f505c3306b44a00994ec8e37116b1365ec4c3c5fce139aefd69dc078e08"


def survey(path, model, spec):
    original = ifcopenshell.open(str(path))
    scale = unit.calculate_unit_scale(original)
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)

    def section(obj):
        geom = ifcopenshell.geom.create_shape(settings, obj)
        points = shape.get_vertices(geom.geometry)
        faces = points[shape.get_faces(geom.geometry)]
        z = points[:, 2]
        low = float(z.min())
        on_floor = np.max(np.abs(faces[:, :, 2] - low), axis=1) < 1e-6
        bottom = sh.union_all(sh.polygons(faces[on_floor, :, :2]))
        require(bottom.area > 0, "Flat bottom " + obj.GlobalId)
        return (
            low,
            float(z.max()),
            rotate(bottom, model["rotation_to_north_deg"], origin=(0, 0)),
        )

    slabs = [(s, *section(s)) for s in original.by_type("IfcSlab") if s.Representation]
    answers = {}
    for room in model["zones"]:
        key = room["key"]
        guid = model["ifc_rooms"][room["id"]]["guid"]
        space = original.by_guid(guid)
        floor, ceiling, p = section(space)
        require(
            space.is_a("IfcSpace")
            and abs(room["z"] - floor) < 1e-6
            and abs(room["h"] + floor - ceiling) < 1e-6
            and p.symmetric_difference(sh.from_wkt(room["wkt"])).area < 0.001,
            "Original space " + key,
        )
        parts = {}
        for s, bottom, top, footprint in slabs:
            if abs(bottom - ceiling) > 1e-6:
                continue
            area = p.intersection(footprint).area
            if area < 1e-6:
                continue
            mat = element.get_material(s)
            (solid,) = [
                i
                for r in s.Representation.Representations
                if r.RepresentationIdentifier == "Body"
                for i in r.Items
            ]
            axis = placement.get_local_placement(
                s.ObjectPlacement
            ) @ placement.get_axis2placement(solid.Position)
            require(
                solid.is_a("IfcExtrudedAreaSolid")
                and mat.LayerSetDirection == "AXIS3"
                and mat.DirectionSense == "POSITIVE"
                and not mat.OffsetFromReferenceLine
                and abs(axis[2, 3] * scale - top) < 1e-6
                and abs(axis[2, 2] + 1) < 1e-8
                and solid.ExtrudedDirection.DirectionRatios == (0, 0, 1),
                "Independent downward stack " + s.GlobalId,
            )
            # Start at the measured bottom, walking the schedule in reverse.
            layers = list(reversed(mat.ForLayerSet.MaterialLayers))
            z = bottom
            hits = []
            for layer in layers:
                end = z + scale * layer.LayerThickness
                if layer.Material.Name in spec["air_layers"]:
                    hits.append((z, end))
                z = end
            require(abs(top - z) < 1e-6 and len(hits) == 1, "Air layer " + key)
            parts[s.GlobalId] = hits[0]
        region = [g for s, lo, hi, g in slabs if s.GlobalId in parts]
        require(
            parts
            and p.difference(sh.union_all(region)).area < 1e-6
            and abs(p.area - math.fsum(p.intersection(x).area for x in region)) < 1e-6,
            "Coverage " + key,
        )
        width = min(x[1] for x in parts.values()) - max(x[0] for x in parts.values())
        reserve = round(1000 * spec["reserved_m"].get(guid, 0), 4)
        remaining = max(0, round(width * 1000 - reserve, 4))
        answers[key] = dict(
            floor_m=floor,
            ceiling_m=ceiling,
            trial=dict(
                space=guid,
                common_mm=round(width * 1000, 4),
                reserve_mm=reserve,
                remaining_mm=remaining,
                gap_margin_mm=round(remaining - 240, 4),
                slabs=sorted(parts),
            ),
        )
    return answers


def topics(path):
    failures = {}
    with ZipFile(path) as bcf:
        for name in bcf.namelist():
            if not name.endswith("/markup.bcf"):
                continue
            item = ElementTree.fromstring(bcf.read(name)).find("Topic")
            title = item.findtext("Title")
            if not title.startswith("indoor_height /"):
                continue
            mark = title.split(" / ")[-1]
            (ref,) = item.findall("Viewpoints/ViewPoint/Viewpoint")
            view = ElementTree.fromstring(
                bcf.read(name.rsplit("/", 1)[0] + "/" + ref.text)
            )
            (uid,) = view.findall("Components/Selection/Component/AuthoringToolId")
            require(
                mark not in failures and item.attrib["TopicStatus"] == "Open",
                "Duplicate or closed issue",
            )
            failures[mark] = (uid.text, item.findtext("Description"))
    return failures


def circuit(part, zone, space, record, body, topic):
    mark = part["mark"]
    name = part["comment"].split(" / ")[0]
    require(
        name in {"FDXM25F9", "FDXM35F9", "FDXM50F9", "FDXM60F9"}
        and not part["pinned"]
        and not part["grouped"],
        "Equipment " + mark,
    )
    ports = [p for p in part["connectors"] if p["domain"] == "DomainHvac"]
    require(
        len(ports) == 2
        and {p["direction"] for p in ports} == {"In", "Out"}
        and all(
            p["physically_connected"]
            and abs(p["origin_m"][2] - part["origin_m"][2]) < 1e-6
            for p in ports
        ),
        "Air ports " + mark,
    )
    elevation = round(1000 * (part["origin_m"][2] - space["floor_m"]), 4)
    bound = min(
        elevation, round((space["ceiling_m"] - space["floor_m"]) * 1000 - 200, 4)
    )
    numbers = [elevation, elevation - 220, elevation - 100, bound, bound - 2500]
    finding = "FAIL" if bound < 2500 else "REVIEW"
    require(
        record["unit"] == mark
        and record["zone"] == zone
        and record["indoor"] == name
        and record["status"].upper() == finding
        and record["alternative"] == space["trial"]
        and all(
            abs(record[k] - v) < 1e-4
            for k, v in zip(
                (
                    "axis_mm",
                    "envelope_mm",
                    "centred_base_mm",
                    "upper_bound_mm",
                    "margin_mm",
                ),
                numbers,
                strict=True,
            )
        ),
        "Independent height " + mark,
    )
    uid, message = topic
    require(
        uid == part["unique_id"]
        and mark in message
        and (finding != "FAIL" or f"Upper bound {bound:g} mm" in message),
        "BCF " + mark,
    )
    fields = [mark, zone, name, *[f"{q:.1f}" for q in numbers], finding]
    trial = space["trial"]
    text = (
        f"{mark} Common layer {trial['common_mm']:.1f} mm / Reserve {trial['reserve_mm']:.1f} mm "
        f"/ Remaining {trial['remaining_mm']:.1f} mm / Margin to 240 mm {trial['gap_margin_mm']:+.1f} mm"
    )
    require(
        body.count(" ".join(fields)) == 1 and body.count(text) == 1, "Report " + mark
    )
    return finding


def notes(root, folder, receipt, info, expected):
    checked = set()
    count = 0
    for i, row in enumerate(info["sheets"], 1):
        label = row["sheet"]
        if not label.startswith("M-0"):
            continue
        drawing = root / label / "Drawing.dwg"
        file = folder / f"sheet-{i:02d}" / "source-export.dxf"
        saved = receipt["sheets"][i - 1]
        require(
            sha(drawing) == saved["sha256"] == info["sha256"][label]
            and sha(file) == saved["export_sha256"],
            "DWG readback " + label,
        )
        ref = read(root / (label + ".json"))["sheet"]
        x, y = ref["window"][:2]
        items = [
            (
                (t.dxf.insert.x - x) / ref["scale"],
                (t.dxf.insert.y - y) / ref["scale"],
                t.dxf.text,
            )
            for t in ezdxf.readfile(file).modelspace().query("TEXT")
        ]
        keys = sorted(
            (
                (b, t)
                for a, b, t in items
                if abs(a - 524) < 0.05 and 169 <= b < 320 and t in expected
            ),
            reverse=True,
        )
        require(
            keys and not checked.intersection(t for b, t in keys), "Plan rows " + label
        )
        bad = 0
        for h, key in keys:
            checked.add(key)
            if expected[key] == "FAIL":
                bad += 1
                require(
                    [
                        v
                        for a, b, v in items
                        if abs(a - 802) < 0.05 and abs(b - h) < 0.05
                    ]
                    == ["CHK"],
                    "Plan flag " + key,
                )
        if bad:
            (note,) = [
                v for a, b, v in items if abs(a - 524) < 0.05 and abs(b - 131) < 0.05
            ]
            require(
                note.startswith(f"HOLD    {bad} indoor unit") and "2500 mm" in note,
                "Height note " + label,
            )
        count += 1
    require(checked == set(expected), "Plan coverage")
    return count


def verify(source, root, folder):
    sealed = read(folder.parent / "readback.json")
    require(
        sha(root / "transmittal.json") == sealed["manifest_sha256"]
        and sha(folder / "reopen.json") == sealed["reopen_sha256"],
        "Independent receipt",
    )
    manifest = read(root / "transmittal.json")
    require(sha(root / "issue.json") == manifest["sha256"]["issue.json"], "Issue")
    info = read(root / "issue.json")
    paths = {
        "Model": "inputs/building.json",
        "Brief": "inputs/brief.json",
        "Proposal": "plan.json",
        "Revit": "Air.rvt",
        "BCF": "Coordination/Coordination.bcf",
    }
    for k, path in paths.items():
        require(sha(root / path) == info["sha256"][k], path)
    b = read(root / paths["Brief"])
    model = read(root / paths["Model"])
    require(
        sha(source)
        == manifest["source_sha256"]
        == model["ifc_sha256"]
        == info["sha256"]["IFC"]
        and (
            "ifc_sha256" not in b["ifc"]
            or b["ifc"]["ifc_sha256"] == manifest["source_sha256"]
        ),
        "IFC",
    )
    spaces = survey(source, model, b["ifc"]["ceiling_study"])
    plan = read(root / paths["Proposal"])
    study = info["indoor_height"]
    require(
        study["source"]["sha256"] == GUIDE
        and study["source"]["page"] == 21
        and (study["minimum_base_mm"], study["body_mm"], study["minimum_void_mm"])
        == (2500, 200, 240)
        and not study["field_verified"]
        and not study["construction_approved"]
        and not info["construction_approved"],
        "Product evidence or approval",
    )
    receipt = read(folder / "reopen.json")
    require(
        receipt["model"]["sha256"] == info["sha256"]["Revit"]
        and receipt["model"]["capture_sha256"] == sha(folder / "services.json")
        and receipt["model"]["revit_exit_code"] == 0,
        "Reopened model",
    )
    native = read(folder / "services.json")
    floors = {t["number"]: t["level_m"] for t in native["enclosures"]}
    require(
        native["units"] == "metres"
        and native["frame"] == "shared"
        and all(abs(floors[k] - r["floor_m"]) < 1e-6 for k, r in spaces.items()),
        "Floor level",
    )
    units = {t["mark"]: t for t in native["elements"] if t["mark"].startswith("U")}
    issues = topics(root / paths["BCF"])
    require(
        units.keys() == issues.keys()
        and len(issues) == len(study["circuits"]) == len(plan["rooms"]),
        "Unit inventory",
    )
    report = root / "Performance.pdf"
    require(sha(report) == info["report_sha256"], "Performance PDF")
    body = " ".join(" ".join(p.extract_text() for p in PdfReader(report).pages).split())
    require(
        "4P550955-1D / p. 21" in body
        and "at least 2500 mm" in body
        and "grants no permission to cut or occupy the slab" in body,
        "Report scope",
    )
    result = {}
    for row in plan["rooms"]:
        key = row["key"]
        (room,) = [r for r in model["zones"] if r["id"] == row["room"]]
        zone = room["key"]
        mark = "U" + key[1:]
        require(
            key not in result
            and room["key"] == row.get("zone_key", key)
            and sh.from_wkt(room["wkt"]).covers(sh.Point(units[mark]["origin_m"][:2])),
            "Room assignment " + key,
        )
        result[key] = circuit(
            units[mark], zone, spaces[zone], study["circuits"][key], body, issues[mark]
        )
    failed = sorted(k for k, v in result.items() if v == "FAIL")
    require(
        set(failed) <= set(info["checks_failed"])
        and study["status"] == ("fail" if failed else "review"),
        "Disposition",
    )
    return dict(
        height_failures=failed,
        bcf=len(issues),
        plans=notes(root, folder, receipt, info, result),
        trials={k: s["trial"] for k, s in spaces.items()},
    )


if __name__ == "__main__":
    print(json.dumps(verify(*map(Path, sys.argv[1:])), indent=2))
