"""Read-only review queue from each issued IFC. The trial's original scores stay unchanged."""

import csv
import json
from pathlib import Path
import sys
from collections import defaultdict

import ifcopenshell
import ifcopenshell.util.element as elem
from shapely.geometry import LineString
from shapely import from_wkt


def check(folder, source):
    model = ifcopenshell.open(str(folder / "Residential.ifc"))
    walls = defaultdict(list)
    for e in source["elements"]:
        if e["kind"] == "WALL":
            walls[e["floor"]].append((e, from_wkt(e["wkt"])))
    data = []
    for seg in model.by_type("IfcDuctSegment") + model.by_type("IfcPipeSegment"):
        props = elem.get_psets(seg)["BSA_Duty"]
        body = seg.Representation.Representations[0].Items[0]
        xyz = [p.Coordinates for p in body.Directrix.Points]
        axis = LineString([p[:2] for p in xyz])
        floor = elem.get_container(seg).Name
        for e, w in walls[floor]:
            if e["z"] > xyz[0][2] or e["z"] + e["h"] < xyz[0][2]:
                continue
            hit = axis.intersection(w)
            if hit.is_empty or hit.length < 0.0001:
                continue
            pt = hit.interpolate(0.5, normalized=True)
            data.append(
                [
                    floor,
                    e["id"],
                    seg.Tag,
                    seg.GlobalId,
                    props["Room"],
                    props["Service"],
                    round(props["Bore_mm"], 2),
                    round(pt.x, 4),
                    round(pt.y, 4),
                    round(xyz[0][2], 4),
                    "Review opening, structure, fire and acoustic requirements",
                ]
            )
    return data


if __name__ == "__main__":
    trial = Path(sys.argv[1])
    for item in json.loads((trial / "frozen.json").read_bytes())["cases"]:
        if item["case"] not in ("case-1", "case-2", "case-3"):
            raise ValueError("Unknown case")
        d = trial / item["case"]
        source = json.loads((d / "inputs/building.json").read_bytes())
        for slot in ("A", "B"):
            if (
                json.loads((d / f"{slot}-operator.json").read_bytes())["status"]
                != "issued"
            ):
                continue
            records = check(d / (slot + "-issue"), source)
            with (d / (slot + "-contacts.csv")).open(
                "w", encoding="utf-8-sig", newline=""
            ) as fp:
                writer = csv.writer(fp)
                writer.writerow(
                    [
                        "floor_id",
                        "wall_id",
                        "run",
                        "ifc_global_id",
                        "room_id",
                        "service",
                        "bore_mm",
                        "x_m",
                        "y_m",
                        "z_m",
                        "review",
                    ]
                )
                writer.writerows(records)
            print(
                item["case"],
                slot,
                "run/wall pairs",
                len(records),
                "distinct walls",
                len(set(x[1] for x in records)),
            )
