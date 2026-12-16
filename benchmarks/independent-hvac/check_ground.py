"""Independent fixed-brief review of ground-coupled split issues."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import ifcopenshell.geom
import ifcopenshell.util.element as rel
import ifcopenshell.util.shape as shape
import ifcopenshell.util.unit as unit
import numpy as np
from pypdf import PdfReader
import shapely as sh
from shapely.affinity import rotate

from check_controls import hourly
from check_program import read, require, sha
from check_schedule import replay, match


def shape_at(obj):
    config = ifcopenshell.geom.settings()
    config.set(config.USE_WORLD_COORDS, True)
    product = ifcopenshell.geom.create_shape(config, obj)
    mesh = product.geometry
    v = shape.get_vertices(mesh)
    return v[shape.get_faces(mesh)]


def face(triangles, z):
    parts = [
        sh.Polygon(t[:, :2])
        for t in triangles
        if np.allclose(t[:, 2], z, rtol=0, atol=1e-6)
    ]
    return sh.union_all([p for p in parts if p.area > 0])


def coverage(archive, site, zone, q, angle, config):
    record = q["evidence"]
    slab = archive.by_guid(record["slab"])
    require(slab.is_a("IfcSlab"), "Wrong support")
    body = shape_at(slab)
    bottom, top = body[:, :, 2].min(), body[:, :, 2].max()
    z = float(site[0, 0, 2])
    p = rotate(sh.from_wkt(zone["wkt"]), -angle, origin=(0, 0))
    for t, plane in [(site, z), (body, top), (body, bottom)]:
        require(face(t, plane).buffer(2e-6).covers(p), "Incomplete floor support")
    match(
        [top, bottom, z, bottom - z],
        [zone["z"], record["underside_m"], record["grade_m"], record["gap_m"]],
        "Elevation",
    )
    require(abs(bottom - z) <= config["max_gap_m"] + 1e-7, "Unsupported gap")
    materials = rel.get_material(slab, should_skip_usage=True).MaterialLayers
    depths = np.array(
        [t.LayerThickness for t in materials]
    ) * unit.calculate_unit_scale(archive)
    names = [t.Material.Name for t in materials]
    match(depths.sum(), top - bottom, "Slab depth")
    match(
        sum(
            d
            for d, n in zip(depths, names, strict=True)
            if n in config["insulation_names"]
        ),
        q["insulation_m"],
        "Insulation",
    )
    return top, bottom, z


def topics(root, failed, rule="ground_contact"):
    zones = read(root / "plan.json")["service_zones"]
    native = read(root / "reopened.json")["items"]
    wanted = {
        frozenset(native[p + k[1:]]["uid"] for p in "SUR")
        for k, v in zones.items()
        if v in failed
    }
    actual = []
    with ZipFile(root / "Coordination/Coordination.bcf") as z:
        for name in z.namelist():
            if not name.endswith("markup.bcf"):
                continue
            doc = ET.fromstring(z.read(name))
            if (doc.findtext("Topic/Title") or "").startswith(rule + " /"):
                relpath = doc.findtext(".//ViewPoint/Viewpoint")
                path = name.rsplit("/", 1)[0] + "/" + relpath
                tree = ET.fromstring(z.read(path))
                ids = tree.findall("Components/Selection/Component/AuthoringToolId")
                actual.append(frozenset(el.text for el in ids))
    require(
        len(wanted) == len(actual) and set(actual) == wanted,
        "Incorrect native BCF selection",
    )
    return len(actual)


def common_inputs(path):
    """Exclude only the slab model and requested meters."""
    for line in path.read_text(encoding="ascii").splitlines():
        kind, label, *data = line.rstrip(";").split(",")
        if kind in ("Foundation:Kiva", "SurfaceProperty:ExposedFoundationPerimeter"):
            continue
        if kind == "BuildingSurface:Detailed" and data[0] == "Floor":
            continue
        if kind in ("Material", "Material:NoMass", "Construction") and (
            label in ("Rbase", "base")
            or label.startswith(("CoreZ", "SkinZ", "SlabZ", "EdgeZ"))
        ):
            continue
        if kind == "Output:Variable" and (
            data[-1] == "Detailed" or data[0] == "Surface Inside Face Temperature"
        ):
            continue
        yield line


def review(root, source):
    info = read(root / "issue.json")
    for k, f in dict(
        Model="inputs/building.json",
        Brief="inputs/brief.json",
        Proposal="plan.json",
        Readback="reopened.json",
        BCF="Coordination/Coordination.bcf",
        Annual="energy/annual.json",
    ).items():
        require(info["sha256"][k] == sha(root / f), k)
    require(sha(source) == info["sha256"]["IFC"], "Source model")
    m = read(root / "inputs/building.json")
    b = read(root / "inputs/brief.json")
    plan = info["ground_review"]
    cfg = b["ifc"]["ground_study"]
    require(cfg == plan["assumption"] and cfg["basis"] == "assumption", "Ground basis")
    rooms = {t["key"]: t for t in m["zones"] if t["base"]}
    require(rooms.keys() == plan["rooms"].keys(), "Room list")
    model = ifcopenshell.open(str(source))
    site = shape_at(model.by_guid(plan["site"]))
    require(np.ptp(site[:, :, 2]) <= 1e-6, "Terrain not level")
    cases = read(root / "energy/annual.json")
    for name in ["base", "ground"]:
        folder = root / "energy" / name
        require(
            sha(folder / "model.idf") == cases[name]["idf_sha256"], "Expanded design"
        )
        require(sha(folder / "climate.epw") == b["simulation"]["epw_sha256"], "Weather")
    require(
        list(common_inputs(root / "energy/base/in.idf"))
        == list(common_inputs(folder / "in.idf")),
        "Non-floor model inputs changed",
    )
    result = replay(root, "ground")
    base = replay(root, "base")
    for key, target in [("primary_kwh", base), ("coupled_kwh", result)]:
        match(plan[key], target["metrics"]["hvac_kwh"], key)
    report = root / "Performance.pdf"
    require(sha(report) == info["report_sha256"], "Report")
    pages = " ".join(
        " ".join(p.extract_text() for p in PdfReader(report).pages).split()
    )
    require(
        "Ground contact and occupied comfort" in pages and "Sensitivity only." in pages,
        "Caveats",
    )
    for h in ["sql_sha256", "idf_sha256"]:
        require(plan[h] == cases["ground"][h] and plan[h] in pages, "Ground hash")
    rows = [
        t.rstrip(";").split(",") for t in (folder / "in.idf").read_text().splitlines()
    ]

    def obj(kind, key):
        (one,) = [r for r in rows if r[:2] == [kind, key]]
        return one

    with closing(
        sqlite3.connect(
            (folder / "eplusout.sql").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        for k, room in rooms.items():
            q = plan["rooms"][k]
            top, bottom, z = coverage(
                model, site, room, q, m["rotation_to_north_deg"], cfg
            )
            sf = obj("BuildingSurface:Detailed", k + "F")
            require(
                sf[2:10]
                == [
                    "Floor",
                    "Slab" + k,
                    k,
                    "",
                    "Foundation",
                    "Soil" + k,
                    "NoSun",
                    "NoWind",
                ],
                "Floor assignment",
            )
            perimeter = float(
                obj("SurfaceProperty:ExposedFoundationPerimeter", k + "F")[3]
            )
            match(perimeter, room["facade_m"], "Exterior length")
            foundation = obj("Foundation:Kiva", "Soil" + k)
            match(float(foundation[13]), top - z, "Grade height")
            core = obj("Material", "Core" + k)
            outer = obj("Material", "Skin" + k)
            match(float(core[3]) + float(outer[3]), top - bottom, "Thickness")
            match(float(outer[3]), q["insulation_m"], "Insulation thickness")
            match(
                0.17 + sum(float(t[3]) / float(t[4]) for t in (core, outer)),
                1 / b["loads"]["base"],
                "Resistance",
            )
            temp = hourly(db, k + "F", "Surface Inside Face Temperature")[2].reshape(
                -1, 24
            )[:, 8:17]
            match(temp.mean(), q["mean_occupied_floor_c"], "Occupied floor temperature")
            match(temp.min(), q["min_occupied_floor_c"], "Minimum temperature")
            before, after = [x["rooms"][k]["inside_h"] for x in (base, result)]
            unmet = result["rooms"][k]["unmet_h"]
            status = "FAIL" if k in result["failed"] else "PASS"
            line = f"{k} {(top - bottom) * 1000:.1f} {(bottom - z) * 1000:+.1f} {perimeter:.2f} {temp.min():.1f} {before[0]} / {before[1]} {after[0]} / {after[1]} {unmet:.2f} {status}"
            require(pages.count(line) == 1, "Ground comparison " + k)
    return dict(
        base=base["metrics"],
        ground=result["metrics"],
        failed=result["failed"],
        bcf=topics(root, set(result["failed"]) & rooms.keys()),
    )


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1]), Path(sys.argv[2]))))
