"""IFC4 communication model. Service planes and terminal interfaces, not vendor solids."""

import math
from collections import defaultdict
from itertools import pairwise
import ifcopenshell as ifc
import ifcopenshell.geom
import ifcopenshell.util.element as elem
import ifcopenshell.util.placement as place
import ifcopenshell.util.system as systems
import ifcopenshell.validate
import shapely as sh
from . import spaces

COLORS = {
    "S": (0.05, 0.43, 0.76),
    "E": (0.86, 0.38, 0.12),
    "F": (0.04, 0.53, 0.42),
    "R": (0.51, 0.25, 0.73),
    "interface": (0.18, 0.23, 0.33),
    "WALL": (0.8, 0.82, 0.81),
    "WINDOW": (0.4, 0.7, 0.85),
    "DOOR": (0.74, 0.64, 0.51),
}


def branches(plan, b, model):
    floors = spaces.parse(model)
    for u in plan["units"]:
        heights = [
            e["h"] + e["z"]
            for e in spaces.homes(floors[str(u["floor"])])[str(u["unit"])]
        ]
        prefix = str(u["floor"]) + "-" + str(u["unit"])
        counts = defaultdict(int)
        for r in u["branches"]:
            service = r["service"]
            counts[service] += 1
            mark = service + str(counts[service]).zfill(2)
            tag = prefix + "-" + mark
            z = min(heights) - b["air"]["layer_offsets_m"][service]
            pts = [(*p, z) for p in r["points"]]
            remote = (
                prefix + "-coil-" + r["room"]
                if service in ("F", "R")
                else tag + "-terminal"
            )
            yield u, r, mark, tag, pts, prefix + "-interface", remote


def build(path, model, brief, plan):
    m = ifc.file(schema="IFC4")

    def make(typ, *args, **kw):
        return m.create_entity("Ifc" + typ, *args, **kw)

    def root(typ, **kw):
        return make(typ, GlobalId=ifc.guid.new(), **kw)

    def xyz(p):
        return make("CartesianPoint", tuple(map(float, p)))

    def axes(p):
        return make("Axis2Placement3D", xyz(p))

    def frame(p=(0, 0, 0)):
        return make("LocalPlacement", None, axes(p))

    context = make(
        "GeometricRepresentationContext", None, "Model", 3, 1.0e-6, axes((0, 0, 0))
    )
    units = make(
        "UnitAssignment",
        [
            make("SIUnit", None, k, None, s)
            for k, s in [
                ("LENGTHUNIT", "METRE"),
                ("AREAUNIT", "SQUARE_METRE"),
                ("VOLUMEUNIT", "CUBIC_METRE"),
            ]
        ],
    )
    project = root(
        "Project",
        Name="Residential retrofit | coordination",
        Description=model.get("credit", "") + " " + model.get("source", ""),
        RepresentationContexts=[context],
        UnitsInContext=units,
    )
    building = root(
        "Building",
        Name=str(model["building"]),
        ObjectPlacement=frame(),
        CompositionType="ELEMENT",
    )

    def aggregate(parent, objs):
        if objs:
            root("RelAggregates", RelatingObject=parent, RelatedObjects=objs)

    aggregate(project, [building])
    direction = make("Direction", (0.0, 0.0, 1.0))
    styles = {}

    def representation(items, key, mode="SweptSolid"):
        if key not in styles:
            rgb = make("ColourRgb", None, *COLORS.get(key, COLORS["WALL"]))
            tint = make("SurfaceStyleShading", rgb, 0.55 if key == "WINDOW" else 0.0)
            styles[key] = make("SurfaceStyle", key, "BOTH", [tint])
        for item in items:
            make("StyledItem", item, [styles[key]])
        return make(
            "ProductDefinitionShape",
            None,
            None,
            [make("ShapeRepresentation", context, "Body", mode, items)],
        )

    def prism(profile, z, h):
        return make("ExtrudedAreaSolid", profile, axes((0, 0, z)), direction, float(h))

    def solid(p, z, h):
        def ring(r):
            return make("Polyline", [xyz(v) for v in r.coords])

        for piece in sh.get_parts(p):
            if piece.geom_type != "Polygon" or piece.area < 0.00001:
                continue
            holes = [ring(r) for r in piece.interiors]
            exterior = ring(piece.exterior)
            curve = (
                make("ArbitraryProfileDefWithVoids", "AREA", None, exterior, holes)
                if holes
                else make("ArbitraryClosedProfileDef", "AREA", None, exterior)
            )
            yield prism(curve, z, h)

    def symbol(pt, z, radius, height, style):
        disk = make(
            "CircleProfileDef",
            "AREA",
            None,
            make("Axis2Placement2D", xyz(pt[:2])),
            float(radius),
        )
        return representation([prism(disk, z, height)], style)

    def annotate(product, **params):
        props = []
        for k, v in params.items():
            val = (
                make("Real", float(v))
                if isinstance(v, (int, float))
                else make("Label", str(v))
            )
            props.append(make("PropertySingleValue", k, None, val))
        pset = root("PropertySet", Name="BSA_Duty", HasProperties=props)
        root(
            "RelDefinesByProperties",
            RelatedObjects=[product],
            RelatingPropertyDefinition=pset,
        )

    levels = spaces.parse(model)
    storeys = {}
    contents = defaultdict(list)
    for f, items in levels.items():
        base = min(e["z"] for e in items)
        storeys[f] = root(
            "BuildingStorey",
            Name=f,
            Elevation=float(base),
            ObjectPlacement=frame((0, 0, base)),
            CompositionType="ELEMENT",
        )
        rooms = []
        openings = [e for e in items if e["category"] == "opening"]
        for e in items:
            k = e["kind"]
            if e["category"] == "area":
                rooms.append(
                    root(
                        "Space",
                        Name=e["id"],
                        LongName=k,
                        ObjectPlacement=frame(),
                        Representation=representation(
                            list(solid(e["p"], e["z"], e["h"])), "space"
                        ),
                        CompositionType="ELEMENT",
                    )
                )
                continue
            t = {
                "WALL": "Wall",
                "COLUMN": "Column",
                "WINDOW": "Window",
                "DOOR": "Door",
                "ENTRANCE_DOOR": "Door",
            }.get(k)
            if not t:
                continue
            z = e["z"]
            upper = z + e["h"]
            openings_here = [
                o for o in openings if t == "Wall" and e["p"].intersects(o["p"])
            ]
            cuts = sorted(
                {z, upper}
                | {
                    a
                    for o in openings_here
                    for a in [o["z"], o["z"] + o["h"]]
                    if z < a < upper
                }
            )
            solids = []
            for low, high in pairwise(cuts):
                if high - low < 0.0001:
                    continue
                p = e["p"]
                for o in openings_here:
                    if o["z"] <= low and o["z"] + o["h"] >= high:
                        p = p.difference(o["p"])
                solids.extend(solid(p, low, high - low))
            if solids:
                contents[f].append(
                    root(
                        t,
                        Name=k + " " + e["id"],
                        Tag=e["id"],
                        ObjectPlacement=frame(),
                        Representation=representation(
                            solids, "DOOR" if t == "Door" else k
                        ),
                    )
                )
        aggregate(storeys[f], rooms)
    aggregate(building, list(storeys.values()))
    ports = defaultdict(list)
    endpoints = {}
    groups = defaultdict(set)

    def couple(upstream, downstream, pt, key, water):
        pair = []
        for obj, role in [(upstream, "SOURCE"), (downstream, "SINK")]:
            port = root(
                "DistributionPort",
                Name=key + " " + role,
                ObjectPlacement=frame(pt),
                FlowDirection=role,
                PredefinedType="PIPE" if water else "DUCT",
            )
            ports[obj].append(port)
            pair.append(port)
        root("RelConnectsPorts", RelatingPort=pair[0], RelatedPort=pair[1])

    for u, r, mark, tag, pts, hub, end in branches(plan, brief, model):
        f = str(u["floor"])
        key = r["service"]
        water = key in ("F", "R")
        offsets = brief["air"]["layer_offsets_m"]
        top = pts[0][2] + offsets[key]
        if hub not in endpoints:
            endpoints[hub] = root(
                "UnitaryEquipment",
                Name="Service interface " + str(u.get("hrv") or "unselected"),
                Tag=hub,
                ObjectPlacement=frame(),
                Representation=symbol(
                    u["hub"],
                    top - max(offsets.values()) - 0.025,
                    0.41,
                    max(offsets.values()),
                    "interface",
                ),
                PredefinedType="USERDEFINED",
                ObjectType="Apartment takeoffs",
            )
            contents[f].append(endpoints[hub])
        if end not in endpoints:
            role = (
                "FCU water connection"
                if water
                else "Outdoor air"
                if key == "S"
                else "Extract"
            )
            z = (
                top - max(offsets["R"], offsets["F"]) - 0.025
                if water
                else pts[-1][2] - 0.055
            )
            body = symbol(
                pts[-1],
                z,
                0.105 if water else 0.12,
                abs(offsets["R"] - offsets["F"]) + 0.05 if water else 0.11,
                key,
            )
            product = root(
                "UnitaryEquipment" if water else "AirTerminal",
                Name=role + " " + r["room"],
                Tag=end,
                ObjectPlacement=frame(),
                Representation=body,
                PredefinedType="USERDEFINED"
                if water
                else "DIFFUSER"
                if key == "S"
                else "GRILLE",
                ObjectType=role,
            )
            endpoints[end] = product
            contents[f].append(product)
            sizing = next((rm for rm in u["rooms"] if rm["id"] == r["room"]), {})
            annotate(
                product,
                Room=r["room"],
                Flow=r["flow"],
                Units="L/s" if water else "m3/h",
                Candidate=(sizing.get("fcu") or "pending") if water else role,
            )
        curve = make("Polyline", [xyz(p) for p in pts])
        disk = make("SweptDiskSolid", curve, float(r["bore_mm"]) / 2000)
        pipe = root(
            "PipeSegment" if water else "DuctSegment",
            Name=tag,
            Tag=tag,
            ObjectPlacement=frame(),
            Representation=representation([disk], key, "AdvancedSweptSolid"),
            PredefinedType="RIGIDSEGMENT",
        )
        contents[f].append(pipe)
        annotate(
            pipe,
            Room=r["room"],
            Service=key,
            Flow=r["flow"],
            Units="L/s" if water else "m3/h",
            Bore_mm=r["bore_mm"],
            Loss_Pa=r["pa"],
        )
        groups[hub, key].update([pipe, endpoints[hub], endpoints[end]])
        for left, right, pt in [
            (endpoints[hub], pipe, pts[0]),
            (pipe, endpoints[end], pts[-1]),
        ]:
            if key in ("E", "R"):
                left, right = right, left
            couple(left, right, pt, tag, water)
    for obj, ps in ports.items():
        root("RelNests", RelatingObject=obj, RelatedObjects=ps)
    for (h, k), members in groups.items():
        system = root(
            "DistributionSystem",
            Name=h + " " + k,
            PredefinedType="VENTILATION" if k in ("S", "E") else "USERDEFINED",
            ObjectType="Ventilation" if k in ("S", "E") else "Two pipe changeover",
        )
        root(
            "RelAssignsToGroup",
            RelatedObjects=sorted(members, key=lambda o: o.id()),
            RelatingGroup=system,
        )
    for f, objs in contents.items():
        if objs:
            root(
                "RelContainedInSpatialStructure",
                RelatingStructure=storeys[f],
                RelatedElements=objs,
            )
    m.write(str(path))


def reopen(path, model, brief, plan):
    m = ifc.open(str(path))
    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(m, logger)
    problems = [d["message"][:240] for d in logger.statements if d["level"] == "error"]
    if problems:
        raise ValueError(f"Invalid IFC ({len(problems)}): {problems[:2]}")
    segments = m.by_type("IfcDuctSegment") + m.by_type("IfcPipeSegment")
    by = {e.Tag: e for e in segments}
    expected = list(branches(plan, brief, model))
    if len(expected) != len(segments) or len(by) != len(segments):
        raise ValueError("Wrong branch count")
    settings = ifcopenshell.geom.settings()

    def check(ok, tag):
        if not ok:
            raise ValueError("IFC readback mismatch " + tag)

    for _, r, mark, tag, pts, hub, end in expected:
        obj = by[tag]
        check(
            place.get_local_placement(obj.ObjectPlacement).tolist()
            == [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]],
            tag,
        )
        p = elem.get_psets(obj)["BSA_Duty"]
        check(
            p["Room"] == r["room"]
            and p["Service"] == r["service"]
            and abs(p["Flow"] - r["flow"]) < 1.0e-6
            and abs(p["Loss_Pa"] - r["pa"]) < 1.0e-5,
            tag,
        )
        body = obj.Representation.Representations[0].Items[0]
        coords = [v.Coordinates for v in body.Directrix.Points]
        check(
            len(pts) == len(coords)
            and all(math.dist(a, b) < 0.0001 for a, b in zip(pts, coords))
            and abs(body.Radius * 2000 - r["bore_mm"]) < 0.001
            and p["Bore_mm"] == r["bore_mm"],
            tag,
        )
        geom = ifcopenshell.geom.create_shape(settings, obj)
        check(len(geom.geometry.verts) > 0, tag)
        ps = systems.get_ports(obj)
        check(len(ps) == 2, tag)
        links = {}
        for port in ps:
            other = systems.get_connected_port(port)
            check(other is not None and systems.get_connected_port(other) == port, tag)
            owner = systems.get_port_element(other)
            loc = place.get_local_placement(port.ObjectPlacement)[:3, 3]
            check(
                math.dist(loc, place.get_local_placement(other.ObjectPlacement)[:3, 3])
                < 0.0001,
                tag,
            )
            check(
                port.FlowDirection != other.FlowDirection and owner.Tag in {hub, end},
                tag,
            )
            if owner.Tag == end:
                check(
                    abs(elem.get_psets(owner)["BSA_Duty"]["Flow"] - r["flow"]) < 1.0e-6,
                    tag,
                )
            links[owner.Tag] = (loc, port.FlowDirection)
        check(
            set(links) == {hub, end}
            and math.dist(links[hub][0], pts[0]) < 0.0001
            and math.dist(links[end][0], pts[-1]) < 0.0001,
            tag,
        )
        check(
            links[hub][1] == ("SINK" if r["service"] in ("S", "F") else "SOURCE")
            and links[hub][1] != links[end][1],
            tag,
        )
    return dict(
        segments=len(segments),
        connections=len(m.by_type("IfcRelConnectsPorts")),
        rooms=len(m.by_type("IfcSpace")),
        schema_errors=len(problems),
    )
