"""Independent fixed-study audit for an IFC4 floor with named WCs and no fixture objects.

Read the source, the two reopened host exports and the actual fan meter. No
authoring or BSA imports. Hold other counting methods for separate review.
"""

from collections import Counter
import json
import math
from pathlib import Path
import sys

import ezdxf
import ifcopenshell.geom
from ifcopenshell.util import element, shape
from pypdf import PdfReader
import shapely as sh
from shapely.affinity import rotate

from check_direct_ventilation import verify as ventilation
from check_split_schematic import verify as schematic, text_and_arrows
from check_program import read, require, sha


def bounds(obj, angle):
    s = ifcopenshell.geom.settings()
    s.set("use-world-coords", True)
    product = ifcopenshell.geom.create_shape(s, obj)
    verts = shape.get_vertices(product.geometry)
    footprint = rotate(sh.MultiPoint(verts[:, :2]), angle, origin=(0, 0)).bounds
    return [*footprint[:2], min(verts[:, 2])], [*footprint[2:], max(verts[:, 2])]


def physical(room, side):
    return {
        x.RelatedBuildingElement.GlobalId
        for x in room.BoundedBy
        if x.RelatedBuildingElement
        and x.PhysicalOrVirtualBoundary == "PHYSICAL"
        and x.InternalOrExternalBoundary == side
    }


def drawings(root, info):
    rows = {}
    registers = []
    elevations = {}
    measures = Counter()
    for meta in info["sheets"]:
        name = meta["sheet"]
        if not name.startswith("M-3"):
            continue
        words, arrows = text_and_arrows(root, info, name)
        title = {s for _, _, s in words}
        if "Transfer air and separate sanitary exhaust" in title:
            registers.append((name, words, arrows))
            for x, y, v in words:
                if (
                    x == 16
                    and (v.startswith("TG") or v.startswith("IP"))
                    and v[2:].isdigit()
                ):
                    values = [t for _, b, t in sorted(words) if abs(b - y) < 0.01]
                    require(v not in rows and len(values) == 10, "cut schedule " + v)
                    rows[v] = values
        if "Internal openings / Wall elevations" in title:
            data = ezdxf.readfile(
                root / name / "reopened/source-export.dxf"
            ).modelspace()
            for dim in data.query("DIMENSION"):
                measures[round(float(dim.get_measurement()), 2)] += 1
            for label in title:
                if label.startswith(("TG", "IP")) and label.split()[0][2:].isdigit():
                    mark = label.split()[0]
                    require(mark not in elevations, "duplicate detail " + mark)
                    elevations[mark] = label
    require(rows.keys() == elevations.keys() and registers, "opening drawing sets")
    return registers, rows, elevations, measures


def check_cut(model, angle, cut, room, wx, width, probes, rows, elevations, dimensions):
    mark = cut["probe"]
    wall = model.by_guid(cut["guid"])
    common = element.get_pset(wall, "Pset_WallCommon")
    require(
        common["LoadBearing"] is False
        and common["IsExternal"] is False
        and not common.get("FireRating")
        and not common.get("AcousticRating"),
        "partition " + mark,
    )
    lo, hi = bounds(wall, angle)
    axis = int(hi[0] - lo[0] > hi[1] - lo[1])
    along = 1 - axis
    centre = cut["centre_m"]
    depth = hi[axis] - lo[axis]
    require(
        axis == cut["axis"]
        and abs(2 * centre[axis] - lo[axis] - hi[axis]) < 0.0001
        and all(
            lo[j] < centre[j] - width / 2 and centre[j] + width / 2 < hi[j]
            for j in (along, 2)
        ),
        "wall section " + mark,
    )
    for rel in wall.HasOpenings:
        op = rel.RelatedOpeningElement
        a, b = bounds(op, angle)
        require(
            any(
                centre[j] + width / 2 <= a[j] or centre[j] - width / 2 >= b[j]
                for j in (along, 2)
            ),
            "existing opening " + mark,
        )
    require(
        math.dist(
            probes[mark], [width, width, 0, depth, depth, depth, depth, 0, 0, 0, 0]
        )
        < 0.0002,
        "clear spans " + mark,
    )
    line = rows.pop(mark)
    require(
        line[:5] == [mark, wx, room, "s" + str(wall.id()), "XY"[axis]]
        and max(
            abs(float(s) - x * 1000)
            for s, x in zip(line[5:], [*centre, width, depth], strict=True)
        )
        < 0.051,
        "cut register " + mark,
    )
    require(
        elevations[mark]
        == f"{mark} / WC {room} / s{wall.id()} / +{'XY'[along]} to right / {width * 1000:g} square / "
        + elevations[mark].split()[-1],
        "elevation " + mark,
    )
    for j in (along, 2):
        target = (centre[j] - lo[j]) * 1000
        nearest = min(
            dimensions, key=lambda v: abs(v - target) if dimensions[v] > 0 else math.inf
        )
        require(
            dimensions[nearest] > 0 and abs(nearest - target) < 0.01, "setout " + mark
        )
        dimensions[nearest] -= 1


def arrow_row(registers, e, r, src, vx, q, net, pa, body):
    key = e["terminal"]
    tag, x, y, words, arrows = next(
        (tag, x, y, words, arrows)
        for tag, words, arrows in registers
        for x, y, v in words
        if v == key and x == 358
    )
    y -= 3
    line = Counter(v for a, b, v in words if y - 24 < b < y + 24)
    volume = q["airflow"] / 3.6
    grille = e["transfer"]["probe"]
    speed = volume / 1000 / net
    for word in (
        e["zone"],
        grille,
        "Room " + e["room"],
        "F" + key,
        "EA" + key,
        "B" + key,
        "DEA" + key,
        f"{src['mark']} {src['airflow'] / 3.6:.2f} in",
        f"{vx['mark']} {vx['airflow'] / 3.6:.2f} out",
        f"{pa:.1f} Pa",
        f"{speed:.3f} m/s",
        f"{net * 10000:.1f} cm2",
    ):
        require(line[word] == 1, "diagram " + word)
    require(line[f"{volume:.2f} L/s"] == 2, "diagram WC flow")
    for a in (196, 346, 527, 702):
        require(
            arrows.pop((a, y, "H-SUPPLY" if a < 400 else "H-EXTRACT", 1), 0) == 2,
            "wrong transfer arrow " + key,
        )
    row = f"{e['zone']} {r} {src['airflow'] / 3.6:.2f} {vx['airflow'] / 3.6:.2f} {grille} {e['room']} Room {key} {volume:.2f} {net * 10000:.1f} {speed:.3f} {pa:.2f}"
    require(
        body.count(row) == 1
        and "Transfer air and separate sanitary exhaust / " + tag in body,
        "report " + key,
    )


def verify(root, source):
    info = read(root / "issue.json")
    evidence = read(root / "inputs/building.json")
    require(sha(source) == evidence["ifc_sha256"], "wrong project IFC")
    config = read(root / "inputs/brief.json")["split"]
    policy = config["sanitary_exhaust"]
    model = ifcopenshell.open(str(source))
    require(
        model.schema == "IFC4"
        and not model.by_type("IfcSanitaryTerminal")
        and not any(
            element.get_type(o) and element.get_type(o).is_a("IfcSanitaryTerminalType")
            for o in model.by_type("IfcFlowTerminal")
        ),
        "use a fixture-based audit",
    )
    rooms = {
        room.GlobalId: room
        for room in model.by_type("IfcSpace")
        if room.LongName in policy["labels"]
        and element.get_aggregate(room).Name == evidence["ifc_scope"]["storey"]
    }
    require(
        set(r.LongName for r in rooms.values()) == set(policy["labels"]), "missing WC"
    )
    records = read(root / "services.json")["balanced_ventilation"]
    wet = {
        v["entry"]["guid"]: v
        for k, v in records["circuits"].items()
        if k.startswith("WX")
    }
    require(
        wet.keys() == rooms.keys() == evidence["sanitary"]["pairs"].keys(),
        "different wet rooms",
    )
    require(
        not records["field_verified"] and not records["construction_approved"],
        "unapproved scope",
    )
    rvt = read(root / "reopened.json")
    items = rvt["items"]
    probes = rvt["survey"]["air_openings"]
    angle = evidence["rotation_to_north_deg"]
    registers, rows, elevations, dims = drawings(root, info)
    text = " ".join(
        " ".join(
            p.extract_text() for p in PdfReader(root / "Performance.pdf").pages
        ).split()
    )
    require(
        "WC loads are outside the thermal model" in text
        and "before cutting" in text
        and policy["source"] in text,
        "scope",
    )
    debits = Counter()
    fan_duct_m = 0
    partitions = 0
    net = policy["free_fraction"] * policy["opening_m"] ** 2
    protected = set(policy["protected_guids"])
    for guid, room in rooms.items():
        c = wet[guid]
        e = c["entry"]
        k = e["terminal"]
        q = items[k]
        (donor,) = [z for z in evidence["zones"] if z["key"] == e["zone"]]
        src = model.by_guid(evidence["ifc_rooms"][donor["id"]]["guid"])
        t = e["transfer"]
        require(
            e["room"] == room.Name
            and donor["kind"] in policy["makeup_uses"]
            and t["guid"] in physical(room, "INTERNAL") & physical(src, "INTERNAL")
            and not protected.intersection([t["guid"], guid, src.GlobalId]),
            "actual shared partition " + k,
        )
        require(
            q["writable_flow"]
            and not q["pinned"]
            and abs(q["airflow"] / 3.6 - policy["per_compartment_lps"]) < 0.001
            and q["airflow"] / 3600 / net <= policy["transfer_ms"] + 1e-8,
            "extract amount " + k,
        )
        lo, hi = bounds(room, angle)
        require(
            all(a < v < b for a, v, b in zip(lo, q["xyz"], hi, strict=True))
            and math.dist(q["xyz"], t["centre_m"]) >= policy["minimum_throw_m"],
            "short circuit " + k,
        )
        check_cut(
            model,
            angle,
            t,
            room.Name,
            k,
            policy["opening_m"],
            probes,
            rows,
            elevations,
            dims,
        )
        origin = room
        duct = items["B" + k]
        fan_duct_m += duct["m"] + items["DEA" + k]["m"]
        if "partition" in c:
            partitions += 1
            origin = model.by_guid(c["via"])
            part = c["partition"]
            require(
                origin.LongName in policy["through_labels"]
                and part["guid"]
                in physical(room, "INTERNAL") & physical(origin, "INTERNAL")
                and not protected.intersection([origin.GlobalId, part["guid"]]),
                "unexpected path " + k,
            )
            span = (
                duct["mm"] / 1000
                + 2 * config["balanced_ventilation"]["opening_margin_m"]
            )
            check_cut(
                model, angle, part, room.Name, k, span, probes, rows, elevations, dims
            )
            p1, p2 = [a["xyz"] for a in duct["ports"]]
            require(
                abs(
                    math.dist(p1, part["centre_m"])
                    + math.dist(part["centre_m"], p2)
                    - math.dist(p1, p2)
                )
                < 1e-6,
                "physical crossing " + k,
            )
        require(
            c["cut"]["guid"] in physical(origin, "EXTERNAL") - protected,
            "wrong exit " + k,
        )
        j = e["zone"][1:]
        debits[j] += q["airflow"] / 3.6
        arrow_row(
            registers,
            e,
            src.Name,
            items["VS" + j],
            items["VX" + j],
            q,
            net,
            policy["transfer_pa"],
            text,
        )
    for j, duty in debits.items():
        require(
            abs((items["VS" + j]["airflow"] - items["VX" + j]["airflow"]) / 3.6 - duty)
            < 0.001,
            "donor " + j,
        )
    require(
        not rows
        and not +dims
        and not any(a for tag, words, a in registers)
        and len(probes) == len(records["circuits"]) + len(elevations),
        "extra openings, dimensions or arrows",
    )
    return dict(
        rooms=len(wet),
        donors=len(debits),
        transferred_lps=sum(debits.values()),
        wet_duct_m=fan_duct_m,
        partitions=partitions,
        opening_probes=11 * len(probes),
        dimensions=2 * len(elevations),
        field_verified=False,
    )


if __name__ == "__main__":
    root, source = map(Path, sys.argv[1:])
    print(
        json.dumps(
            dict(
                ventilation=ventilation(root),
                schematic=schematic(root),
                sanitary=verify(root, source),
            ),
            indent=2,
        )
    )
