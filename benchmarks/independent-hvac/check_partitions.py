"""Independent wall-mass audit for the fixed occupied-room development task."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

import ifcopenshell
import ifcopenshell.util.element as rel
import ifcopenshell.util.unit as unit
import numpy as np
from pypdf import PdfReader
import shapely as sh
from shapely.affinity import rotate

from check_ground import shape_at, topics
from check_program import read, require, sha
from check_schedule import replay, match


def footprint(w):
    triangles = shape_at(w)
    return sh.union_all([p for t in triangles if (p := sh.Polygon(t[:, :2])).area > 0])


def raw_layers(wall, properties, scale):
    material = rel.get_material(wall, should_skip_usage=True)
    values = []
    for layer in material.MaterialLayers:
        mat = layer.Material
        d = rel.get_psets(mat)["Thermal"]["Density"]
        p = properties[mat.Name]
        values.append([layer.LayerThickness * scale, p["w_mk"], d, p["j_kgk"]])
    return np.array(values)


def totals(layers):
    t, k, d, c = np.array(layers).T
    return [t.sum(), (t / k).sum(), (t * d).sum(), (t * d * c).sum()]


def common(path, replace):
    for line in path.read_text(encoding="ascii").splitlines():
        row = line.rstrip(";").split(",")
        if row[0] == "Output:Variable" and row[-1] == "Detailed":
            continue
        if row[0] in ("Material", "Construction") and row[1].startswith("PARTITION"):
            continue
        if row[0] == "BuildingSurface:Detailed" and row[1] in replace:
            require(row[2] == "Wall" and row[6] == "Adiabatic", "Boundary class")
            row[3] = "Shared"
        yield row


def audit(root, source):
    info = read(root / "issue.json")
    for tag, file in {
        "Model": "inputs/building.json",
        "Brief": "inputs/brief.json",
        "Annual": "energy/annual.json",
        "Proposal": "plan.json",
        "Readback": "reopened.json",
    }.items():
        require(sha(root / file) == info["sha256"][tag], tag)
    require(sha(source) == info["sha256"]["IFC"], "Original IFC")
    doc = ifcopenshell.open(str(source))
    model = read(root / "inputs/building.json")
    brief = read(root / "inputs/brief.json")
    plan = info["partition_review"]
    properties = brief["ifc"]["partition_study"]
    require(
        properties == plan["assumption"]
        and properties["basis"] == "assumption"
        and plan["applied_to_design"] is False
        and plan["field_verified"] is False,
        "Thermal assumptions",
    )
    scale = unit.calculate_unit_scale(doc)
    cases = read(root / "energy/annual.json")
    for case in ("base", "partition"):
        folder = root / "energy" / case
        require(sha(folder / "model.idf") == cases[case]["idf_sha256"], "Model")
        require(
            sha(folder / "climate.epw") == brief["simulation"]["epw_sha256"], "Weather"
        )
    report = root / "Performance.pdf"
    require(sha(report) == info["report_sha256"], "PDF")
    content = " ".join(
        " ".join(p.extract_text() for p in PdfReader(report).pages).split()
    )
    for h in ("sql_sha256", "idf_sha256"):
        require(
            plan[h] == cases["partition"][h] and plan[h] in content, "Report digest"
        )
    before, after = [replay(root, name) for name in ("base", "partition")]
    for k, v in [("primary_kwh", before), ("study_kwh", after)]:
        match(plan[k], v["metrics"]["hvac_kwh"], "HVAC electricity")
    used = set()
    held = {}
    gaps = set()
    walls = {}
    for zone in model["zones"]:
        k = zone["key"]
        room = doc.by_guid(model["ifc_rooms"][zone["id"]]["guid"])
        members = {
            t.RelatedBuildingElement
            for t in room.BoundedBy
            if t.RelatedBuildingElement
            and t.RelatedBuildingElement.is_a("IfcWall")
            and t.InternalOrExternalBoundary == "INTERNAL"
            and t.PhysicalOrVirtualBoundary == "PHYSICAL"
        }
        polygons = {w: footprint(w) for w in members}
        missing = []
        count = 0
        for i, e in enumerate(zone["edges"]):
            if e["out"]:
                continue
            count += 1
            tag = k + "W" + str(i)
            line = rotate(
                sh.LineString([e["a"], e["b"]]),
                -model["rotation_to_north_deg"],
                origin=(0, 0),
            )
            gap = line.difference(
                sh.union_all(list(polygons.values())).buffer(2e-6)
            ).length
            f = plan["faces"][tag]
            match(f["area_m2"], line.length * zone["h"], "Surface area")
            if gap > 1e-5:
                require(
                    "reason" in f and "construction" not in f,
                    "Unsupported partition " + tag,
                )
                held[tag] = round(gap, 4)
                gaps.add(k)
                missing.append("W" + str(i))
                continue
            contact = [
                w
                for w, p in polygons.items()
                if line.intersection(p.buffer(2e-6)).length > 1e-5
            ]
            require(
                contact and sorted(w.GlobalId for w in contact) == sorted(f["walls"]),
                "Host wall " + tag,
            )
            for w in contact:
                layers = raw_layers(w, properties["properties"], scale)
                require(np.allclose(layers, layers[::-1]), "Asymmetric partition")
                match(
                    totals(layers),
                    totals(plan["constructions"][f["construction"]]),
                    "Wall depth, resistance, mass and heat capacity",
                )
                walls[tag] = totals(layers)
            used.add(tag)
        a, b = [v["rooms"][k]["inside_h"] for v in (before, after)]
        unmet = after["rooms"][k]["unmet_h"]
        status = "FAIL" if k in after["failed"] else "PASS"
        fallback = ", ".join(missing) if missing else "None"
        line = f"{k} {count - len(missing)} / {count} {fallback} {a[0]} / {a[1]} {b[0]} / {b[1]} {b[1] - a[1]:+d} {unmet:.2f} {status}"
        require(content.count(line) == 1, "Report hours " + k)

    require(used | held.keys() == plan["faces"].keys(), "Wall scope")
    require(
        list(common(root / "energy/base/in.idf", set()))
        == list(common(folder / "in.idf", used)),
        "Changed non-wall inputs",
    )
    with closing(
        sqlite3.connect(
            (folder / "eplusout.sql").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        for name, f in plan["faces"].items():
            (record,) = db.execute(
                """SELECT s.SurfaceIndex=s.ExtBoundCond,c.Name,s.GrossArea FROM Surfaces s
                 JOIN Constructions c USING(ConstructionIndex) WHERE s.SurfaceName=?""",
                (name,),
            ).fetchall()
            require(
                record[0] and record[1] == f.get("construction", "SHARED"),
                "EnergyPlus wall " + name,
            )
            match(record[2], f["area_m2"], "Gross area")
            if name in used:
                material = db.execute(
                    """SELECT m.Thickness,m.Conductivity,m.Density,m.SpecHeat
                    FROM Constructions c JOIN ConstructionLayers l USING(ConstructionIndex)
                    JOIN Materials m USING(MaterialIndex) WHERE c.Name=? ORDER BY l.LayerIndex""",
                    (record[1],),
                ).fetchall()
                match(totals(material), walls[name], "Executed thermal response")
    return dict(
        complete=len(used),
        bcf=topics(root, gaps | set(after["failed"]), "partition_mass"),
        gaps_m=held,
        base=before["metrics"],
        partition=after["metrics"],
        failed=after["failed"],
    )


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1]), Path(sys.argv[2]))))
