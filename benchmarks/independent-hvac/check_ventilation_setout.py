"""Independent check of straight wall-to-hood dimensions on native air plans."""

import math

import ezdxf
from ezdxf import bbox
import shapely as sh

from check_program import read, require, sha


def endpoints(elements, parts, circuit):
    item = circuit["entry"]
    cut = circuit["cut"]
    wall = elements[cut["wall"]]
    require(wall["kind"] == "WALL" and wall["guid"] == cut["guid"], "Wall identity")
    a, b = (parts[item[k]]["origin_m"] for k in ("terminal", "hood"))
    crossing = sh.from_wkt(wall["wkt"]).intersection(sh.LineString([a[:2], b[:2]]))
    require(
        crossing.geom_type == "LineString"
        and crossing.length > 0
        and abs(crossing.length - cut["depth_m"]) < 0.0002
        and abs(a[2] - b[2]) < 0.0002
        and math.dist([crossing.centroid.x, crossing.centroid.y, b[2]], cut["centre_m"])
        < 0.0002,
        "Wall crossing " + item["terminal"],
    )
    return [[1000 * t for t in q] for q in (crossing.centroid.coords[0], b[:2])]


def extract(name, dims, ends):
    a, b = ends
    matches = [
        d
        for d in dims
        if any(
            math.dist(p, d.dxf.defpoint2.vec2) < 0.2
            and math.dist(q, d.dxf.defpoint3.vec2) < 0.2
            for p, q in ((a, b), (b, a))
        )
    ]
    require(len(matches) == 1, "Dimension witnesses " + name)
    dim = matches[0]
    labels = [p for p in dim.virtual_entities() if p.dxftype() == "MTEXT"]
    value = math.dist(a, b)
    require(
        dim.dxf.layer == "H-DIM"
        and not dim.dxf.invisible
        and dim.dxf.text == "<>"
        and abs(dim.get_measurement() - value) < 0.2
        and len(labels) == 1
        and abs(float(labels[0].plain_text()) - value) < 0.02,
        "Dimension display " + name,
    )
    dims.remove(dim)
    return round(value, 3)


def visible_tags(ms, labels, anchors, scale):
    """Use measured font bounds and dimension primitives, excluding the page border."""
    shapes = []
    for e in ms.query("LINE LWPOLYLINE DIMENSION"):
        if e.dxf.layer == "BSA_DOC_FRAME":
            continue
        for obj in e.virtual_entities() if e.dxftype() == "DIMENSION" else [e]:
            if obj.dxftype() == "LINE":
                shapes.append(sh.LineString([obj.dxf.start.vec2, obj.dxf.end.vec2]))
            elif obj.dxftype() == "LWPOLYLINE":
                pts = list(obj.vertices_in_wcs())
                shapes.append(sh.Polygon(pts) if obj.closed else sh.LineString(pts))
            else:
                bounds = bbox.extents([obj])
                if bounds.has_data:
                    shapes.append(sh.box(*bounds.extmin.vec2, *bounds.extmax.vec2))
    tree = sh.STRtree(shapes)
    boxes = []
    for tag, e in labels.items():
        extent = bbox.extents([e])
        require(
            extent.has_data and not e.dxf.invisible and e.dxf.layer == "H-NOTE",
            "Hidden " + tag,
        )
        box = sh.box(*extent.extmin.vec2, *extent.extmax.vec2)
        require(
            not len(tree.query(box, predicate="intersects"))
            and all(box.disjoint(b) for b in boxes),
            "Tag overlaps geometry " + tag,
        )
        point = box.centroid
        distance = point.distance(anchors[tag])
        require(
            all(
                point.distance(q) > distance + 0.2 * scale
                for key, q in anchors.items()
                if key != tag
            ),
            "Ambiguous " + tag,
        )
        boxes.append(box)


def verify(root, parts):
    info = read(root / "issue.json")
    require(
        sha(root / "services.json") == info["sha256"]["Services"], "Service identity"
    )
    circuits = read(root / "services.json")["balanced_ventilation"]["circuits"]
    elements = {x["id"]: x for x in read(root / "inputs/building.json")["elements"]}
    routes = {
        t: [c["entry"][k] for k in ("terminal", "fan", "hood")]
        for t, c in circuits.items()
    }
    expected = {v for row in routes.values() for v in row}
    result = {}
    for sheet in info["sheets"]:
        code = sheet["sheet"]
        if not code.startswith("M-3"):
            continue
        paper = read(root / (code + ".json"))["sheet"]
        path = root / code / "reopened/source-export.dxf"
        require(
            sha(path)
            == read(root / code / "drawing-result.json")["native_export_sha256"],
            "Native export " + code,
        )
        ms = ezdxf.readfile(path).modelspace()
        # The transfer register also mentions WC terminals above the table rule.
        if not any(
            " ".join(e.dxf.text.split()) == "04 Room and fan duties"
            for e in ms.query("TEXT")
        ):
            continue
        scale = paper["scale"]
        x0, y0 = paper["window"][:2]
        labels = [
            e
            for e in ms.query("TEXT")
            if e.dxf.text in expected
            and (e.dxf.insert.y - y0) / scale > 217
            and (e.dxf.insert.x - x0) / scale < 576
        ]
        tags = {e.dxf.text: e for e in labels}
        ids = sorted(set(tags) & set(circuits))
        require(
            ids
            and len(labels) == len(tags)
            and set(tags) == {key for t in ids for key in routes[t]},
            "Plan tags " + code,
        )
        dims = list(ms.query("DIMENSION"))
        anchors = {
            k: sh.Point([1000 * v for v in parts[k]["origin_m"][:2]]) for k in tags
        }
        visible_tags(ms, tags, anchors, scale)
        for t in ids:
            require(t not in result, "Duplicate " + t)
            result[t] = dict(
                sheet=code, mm=extract(t, dims, endpoints(elements, parts, circuits[t]))
            )
        require(not dims, "Unexpected ventilation dimension " + code)
    require(result.keys() == circuits.keys(), "Incomplete wall-to-hood dimensions")
    return result
